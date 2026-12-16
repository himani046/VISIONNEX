from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
from typing import Any

import cv2
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.services.hybrid_detector import HybridDetector
from app.services.track_postprocessing import build_track_labels

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("visionnex")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VISIONNEX_", env_file=Path(__file__).resolve().parents[1] / ".env", extra="ignore")
    vehicle_weights: str = "./backend/models/UVH-26-MV-DAMO-YOLO-L.pth"
    damo_repo: str = "./third_party/DAMO-YOLO"
    damo_config: str = "./third_party/DAMO-YOLO/configs/uvh26_damoyolo_L.py"
    people_model: str = "yolo26x.pt"
    vehicle_confidence: float = 0.25
    people_confidence: float = 0.30
    signal_confidence: float = 0.25
    vehicle_nms_iou: float = 0.85
    tracker_activation: float = 0.25
    lost_track_buffer: int = 45
    people_imgsz: int = 960
    device: str | None = None
    frame_stride: int = 1
    max_upload_mb: int = 500
    storage_dir: str = "./data"
    cors_origins: str = "http://localhost:5173"


settings = Settings()
ROOT = Path(settings.storage_dir).resolve()
UPLOADS = ROOT / "uploads"
ROOT.mkdir(parents=True, exist_ok=True)
UPLOADS.mkdir(parents=True, exist_ok=True)
DB_PATH = ROOT / "visionnex.sqlite3"

# Keep the demo router on the exact same configured SQLite database, including .env overrides.
os.environ["VISIONNEX_STORAGE_DIR"] = str(ROOT)
from app.demo_api import router as demo_router  # noqa: E402
from app.portal_api import router as portal_router  # noqa: E402
from app.reid_api import router as reid_router  # noqa: E402

app = FastAPI(
    title="VISIONNEX API",
    version="0.1.0",
    description="Video ingestion and hybrid UVH-26 vehicle + YOLO26x people/signal detection with ByteTrack. Outputs are research/demo results, not authenticated evidence.",
)
app.include_router(demo_router)
app.include_router(portal_router)
app.include_router(reid_router)
from app.kaggle_api import router as kaggle_router  # noqa: E402
app.include_router(kaggle_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()
_cancel_requested: set[str] = set()
_hybrid_detector: HybridDetector | None = None
_model_lock = threading.Lock()
_inference_lock = threading.Lock()


@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db() -> None:
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS detections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            frame INTEGER NOT NULL,
            timestamp_sec REAL NOT NULL,
            track_id INTEGER,
            class_id INTEGER NOT NULL,
            object_type TEXT NOT NULL DEFAULT 'unknown',
            class_name TEXT NOT NULL,
            confidence REAL NOT NULL,
            x1 REAL NOT NULL, y1 REAL NOT NULL, x2 REAL NOT NULL, y2 REAL NOT NULL
        )
        """)
        # Backward-compatible migration for databases created by earlier builds.
        columns = {row["name"] for row in con.execute("PRAGMA table_info(detections)")}
        if "object_type" not in columns:
            con.execute("ALTER TABLE detections ADD COLUMN object_type TEXT NOT NULL DEFAULT 'unknown'")
        con.execute("CREATE INDEX IF NOT EXISTS idx_detections_job ON detections(job_id, frame)")
        con.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            completed_at TEXT,
            total_frames INTEGER DEFAULT 0,
            processed_frames INTEGER DEFAULT 0,
            detection_count INTEGER DEFAULT 0,
            error TEXT,
            source_path TEXT,
            camera_id TEXT
        )
        """)
        job_columns = {row["name"] for row in con.execute("PRAGMA table_info(jobs)")}
        if "source_path" not in job_columns:
            con.execute("ALTER TABLE jobs ADD COLUMN source_path TEXT")
        if "camera_id" not in job_columns:
            con.execute("ALTER TABLE jobs ADD COLUMN camera_id TEXT")


@app.on_event("startup")
def startup() -> None:
    init_db()


def update_job(job_id: str, **values: Any) -> None:
    with _jobs_lock:
        if job_id in _jobs:
            _jobs[job_id].update(values)


def cancellation_requested(job_id: str) -> bool:
    with _jobs_lock:
        return job_id in _cancel_requested


def mark_cancelled(job_id: str) -> None:
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job:
            return
        job.update(status="cancelled", completed_at=datetime.now(timezone.utc).isoformat())
        snapshot = dict(job)
    persist_job(snapshot)


def mark_completed(job_id: str, processed_frames: int, detection_count: int) -> None:
    # Finalize under the same lock used by the cancel endpoint so a late
    # cancellation cannot be acknowledged after the job has completed.
    with _jobs_lock:
        job = _jobs[job_id]
        if job_id in _cancel_requested:
            job.update(status="cancelled", completed_at=datetime.now(timezone.utc).isoformat())
        else:
            job.update(
                status="completed",
                processed_frames=processed_frames,
                detection_count=detection_count,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
        snapshot = dict(job)
    persist_job(snapshot)


def get_hybrid_detector() -> HybridDetector:
    global _hybrid_detector
    with _model_lock:
        if _hybrid_detector is None:
            log.info("Loading native UVH-26 DAMO checkpoint: %s", settings.vehicle_weights)
            log.info("Loading people/signal model: %s", settings.people_model)
            _hybrid_detector = HybridDetector(
                vehicle_weights=settings.vehicle_weights,
                damo_repo=settings.damo_repo,
                damo_config=settings.damo_config,
                people_model_path=settings.people_model,
                vehicle_conf=settings.vehicle_confidence,
                people_conf=settings.people_confidence,
                signal_conf=settings.signal_confidence,
                vehicle_nms_iou=settings.vehicle_nms_iou,
                tracker_activation=settings.tracker_activation,
                lost_track_buffer=settings.lost_track_buffer,
                people_imgsz=settings.people_imgsz,
                device=settings.device,
            )
        return _hybrid_detector


def persist_job(job: dict[str, Any]) -> None:
    with db() as con:
        con.execute("""
        INSERT OR REPLACE INTO jobs
        (id, filename, status, created_at, completed_at, total_frames, processed_frames, detection_count, error, source_path, camera_id)
        VALUES (:id, :filename, :status, :created_at, :completed_at, :total_frames, :processed_frames, :detection_count, :error, :source_path, :camera_id)
        """, {**job, "source_path": job.get("video_path") or job.get("source_path"), "camera_id": job.get("camera_id")})


def _run_inference(job_id: str, video_path: str) -> None:
    if cancellation_requested(job_id):
        mark_cancelled(job_id)
        return
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        update_job(job_id, status="failed", error="OpenCV could not open this video.", completed_at=datetime.now(timezone.utc).isoformat())
        persist_job(_jobs[job_id])
        return

    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
    fps = fps if fps > 0 else 25.0
    if cancellation_requested(job_id):
        cap.release()
        mark_cancelled(job_id)
        return
    update_job(job_id, status="processing", total_frames=total)
    persist_job(_jobs[job_id])
    frame_index = 0
    processed = 0
    total_detections = 0
    batch: list[tuple[Any, ...]] = []

    try:
        detector = get_hybrid_detector()
        # Track IDs are scoped to this video job, never shared between jobs.
        detector.reset_trackers()
        while True:
            if cancellation_requested(job_id):
                break
            ok, frame = cap.read()
            if not ok:
                break
            current = frame_index
            frame_index += 1
            if current % max(1, settings.frame_stride) != 0:
                continue

            detections = detector.predict(frame)
            processed += 1
            for detection in detections:
                x1, y1, x2, y2 = detection.xyxy
                batch.append((
                    job_id, current, current / fps, detection.track_id,
                    detection.class_id, detection.object_type,
                    detection.class_name, detection.confidence,
                    x1, y1, x2, y2,
                ))
                total_detections += 1

            if len(batch) >= 500:
                with db() as con:
                    con.executemany("""
                    INSERT INTO detections
                    (job_id, frame, timestamp_sec, track_id, class_id, object_type, class_name, confidence, x1, y1, x2, y2)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, batch)
                batch.clear()

            if processed % 5 == 0:
                update_job(job_id, processed_frames=frame_index, detection_count=total_detections)
                persist_job(_jobs[job_id])

        if batch:
            with db() as con:
                con.executemany("""
                INSERT INTO detections
                (job_id, frame, timestamp_sec, track_id, class_id, object_type, class_name, confidence, x1, y1, x2, y2)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, batch)

        mark_completed(job_id, frame_index, total_detections)
    except Exception as exc:
        log.exception("Inference failed for job %s", job_id)
        update_job(job_id, status="failed", error=str(exc), completed_at=datetime.now(timezone.utc).isoformat())
        persist_job(_jobs[job_id])
    finally:
        cap.release()


def run_inference(job_id: str, video_path: str) -> None:
    # Persistent tracker state must not be shared by concurrent video jobs.
    with _inference_lock:
        _run_inference(job_id, video_path)


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "VISIONNEX API", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "visionnex-api"}


@app.get("/api/v1/models")
def models() -> dict[str, Any]:
    return {
        "detectors": {
            "vehicles": "Native UVH-26 DAMO-YOLO-L (.pth)",
            "people_and_signals": settings.people_model,
        },
        "vehicle_postprocessing": "Confidence filter + class-agnostic torchvision NMS",
        "vehicle_nms_iou": settings.vehicle_nms_iou,
        "tracker": "Independent supervision ByteTrack streams (vehicles and people)",
        "tracker_activation": settings.tracker_activation,
        "lost_track_buffer": settings.lost_track_buffer,
        "vehicle_confidence": settings.vehicle_confidence,
        "people_confidence": settings.people_confidence,
        "signal_confidence": settings.signal_confidence,
        "people_imgsz": settings.people_imgsz,
        "device": settings.device or "auto",
        "frame_stride": settings.frame_stride,
        "loaded": _hybrid_detector is not None,
    }


@app.post("/api/v1/videos", status_code=202)
async def upload_video(background: BackgroundTasks, file: UploadFile = File(...), camera_id: str | None = Form(default=None)) -> dict[str, Any]:
    allowed = {".mp4", ".avi", ".mov", ".mkv", ".m4v"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(415, "Unsupported video format. Use mp4, avi, mov, mkv or m4v.")

    if camera_id:
        with db() as con:
            camera = con.execute("SELECT id FROM cameras WHERE id=?", (camera_id,)).fetchone()
        if camera is None:
            raise HTTPException(404, "Selected camera was not found. Register it before uploading footage.")

    job_id = str(uuid.uuid4())
    destination = UPLOADS / f"{job_id}{suffix}"
    size = 0
    try:
        with destination.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_mb * 1024 * 1024:
                    out.close()
                    destination.unlink(missing_ok=True)
                    raise HTTPException(413, f"Video exceeds {settings.max_upload_mb} MB limit.")
                out.write(chunk)
    finally:
        await file.close()

    job = {
        "id": job_id,
        "filename": Path(file.filename or destination.name).name,
        "status": "queued",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": None,
        "total_frames": 0,
        "processed_frames": 0,
        "detection_count": 0,
        "error": None,
        "video_path": str(destination),
        "camera_id": camera_id,
    }
    with _jobs_lock:
        _jobs[job_id] = job
    persist_job(job)
    background.add_task(run_inference, job_id, str(destination))
    return {"job_id": job_id, "status": "queued", "message": "Video accepted for hybrid UVH-26 + YOLO26x detection and ByteTrack processing."}


@app.get("/api/v1/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    with _jobs_lock:
        job = _jobs.get(job_id)
    if job is None:
        with db() as con:
            row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Job not found.")
        job = dict(row)
    response = {k: v for k, v in job.items() if k not in {"video_path", "source_path"}}
    response["annotated_video_ready"] = (ROOT / "rendered" / f"{job_id}_annotated.mp4").is_file()
    return response


@app.post("/api/v1/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    """Cancel an in-process job or a persisted Kaggle job."""
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is not None:
            if job["status"] not in {"queued", "processing"}:
                raise HTTPException(409, f"Cannot cancel a job with status '{job['status']}'.")
            _cancel_requested.add(job_id)
            job["cancel_requested"] = True
            snapshot = dict(job)
            persist_job(snapshot)
            return {"job_id": job_id, "status": snapshot["status"],
                    "cancel_requested": True,
                    "message": "Cancellation requested. Local inference will stop after the current inference step."}

    # Kaggle-uploaded jobs are persisted in SQLite and are not present in the
    # local process's _jobs dictionary. Previously this path returned 404,
    # leaving their dashboard status stuck at QUEUED.
    with db() as con:
        row = con.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Job not found.")
        if row["status"] not in {"queued", "processing"}:
            raise HTTPException(409, f"Cannot cancel a job with status '{row['status']}'.")
        con.execute(
            "UPDATE jobs SET status='cancelled', completed_at=?, error=? WHERE id=?",
            (datetime.now(timezone.utc).isoformat(),
             "Cancelled by user. Any already-running Kaggle computation may finish, but its result will not be imported.",
             job_id),
        )
    return {"job_id": job_id, "status": "cancelled", "cancel_requested": False,
            "message": "Job marked cancelled. An already-running Kaggle kernel may continue until its current run ends."}


def _render_annotated_video(job_id: str) -> Path:
    """Render the original uploaded video with persisted SQLite detections."""
    with db() as con:
        job = con.execute("SELECT filename, status, source_path FROM jobs WHERE id=?", (job_id,)).fetchone()
        if job is None:
            raise HTTPException(404, "Job not found.")
        if job["status"] != "completed":
            raise HTTPException(409, "Annotated video is available after processing completes.")
        rows = con.execute("""
            SELECT frame, track_id, object_type, class_name, confidence,
                   x1, y1, x2, y2
            FROM detections WHERE job_id=? ORDER BY frame, id
        """, (job_id,)).fetchall()

    source = Path(job["source_path"]).resolve() if job["source_path"] else None
    if source is None or not source.is_file():
        source_candidates = list(UPLOADS.glob(f"{job_id}.*"))
        source = source_candidates[0] if source_candidates else None
    if source is None or not source.is_file():
        raise HTTPException(404, "Original uploaded video was not found on this API host.")
    output_dir = ROOT / "rendered"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{job_id}_annotated.mp4"

    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise HTTPException(500, "OpenCV could not reopen the original video.")
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0) or 25.0
    if width <= 0 or height <= 0:
        cap.release()
        raise HTTPException(500, "Original video has invalid dimensions.")

    # Apply the exact notebook post-processing to persisted rows only.
    # This does not rerun DAMO-YOLO, YOLO26x, or ByteTrack.
    track_labels = build_track_labels(rows, str(job["filename"]))
    by_frame: dict[int, list[Any]] = {}
    for row in rows:
        detection = dict(row)
        track_id = detection["track_id"]
        key = (str(detection["object_type"]), int(track_id)) if track_id is not None else None
        stable = track_labels.get(key, {}) if key is not None else {}
        detection["stable_class"] = stable.get("stable_class", detection["class_name"])
        detection["display_class"] = stable.get("display_class", detection["class_name"])
        detection["class_consistency"] = stable.get("class_consistency", 1.0)
        detection["verification_status"] = stable.get("verification_status", "untracked")
        by_frame.setdefault(int(detection["frame"]), []).append(detection)

    temporary_path = output_path.with_name(output_path.stem + ".tmp.mp4")
    writer = cv2.VideoWriter(
        str(temporary_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        cap.release()
        raise HTTPException(500, "Could not initialize MP4 video writer.")

    frame_index = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            for detection in by_frame.get(frame_index, []):
                kind = str(detection["object_type"])
                color = (40, 190, 90) if kind == "vehicle" else ((30, 150, 255) if kind == "person" else (0, 210, 255))
                x1, y1, x2, y2 = (int(round(detection[k])) for k in ("x1", "y1", "x2", "y2"))
                x1, x2 = max(0, min(width - 1, x1)), max(0, min(width - 1, x2))
                y1, y2 = max(0, min(height - 1, y1)), max(0, min(height - 1, y2))
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                track = detection["track_id"]
                track_text = f" ID {track}" if track is not None else ""
                label = f"{detection['display_class']}{track_text} {float(detection['confidence']):.2f}"
                font = cv2.FONT_HERSHEY_SIMPLEX
                scale, thickness = 0.55, 2
                (tw, th), baseline = cv2.getTextSize(label, font, scale, thickness)
                top = max(0, y1 - th - baseline - 6)
                cv2.rectangle(frame, (x1, top), (min(width - 1, x1 + tw + 8), y1), color, -1)
                cv2.putText(frame, label, (x1 + 4, max(th + 2, y1 - baseline - 3)),
                            font, scale, (255, 255, 255), thickness, cv2.LINE_AA)
            cv2.putText(frame, f"VISIONNEX  |  Frame {frame_index}", (18, 32),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2, cv2.LINE_AA)
            writer.write(frame)
            frame_index += 1
    finally:
        cap.release()
        writer.release()

    if frame_index == 0 or not temporary_path.exists() or temporary_path.stat().st_size == 0:
        temporary_path.unlink(missing_ok=True)
        raise HTTPException(500, "Annotated video rendering produced no frames.")
    # OpenCV's mp4v output is not reliably playable in Chromium browsers.
    # Re-encode to H.264 + yuv420p and move the MP4 index to the front for web playback.
    encoded_path = output_path.with_name(output_path.stem + ".h264.tmp.mp4")
    try:
        import imageio_ffmpeg

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg, "-y", "-i", str(temporary_path),
                "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                str(encoded_path),
            ],
            check=True, capture_output=True, text=True,
        )
        if not encoded_path.exists() or encoded_path.stat().st_size == 0:
            raise RuntimeError("H.264 encoder produced an empty file.")
        encoded_path.replace(output_path)
    except Exception as exc:
        encoded_path.unlink(missing_ok=True)
        temporary_path.unlink(missing_ok=True)
        raise HTTPException(
            500,
            f"Could not encode browser-compatible H.264 video: {exc}",
        ) from exc
    temporary_path.unlink(missing_ok=True)
    output_path.with_suffix(".h264-ready").write_text("h264", encoding="utf-8")
    return output_path


@app.post("/api/v1/jobs/{job_id}/annotated-video")
def create_annotated_video(job_id: str) -> dict[str, Any]:
    # Always rebuild so an older raw-label render is never served after
    # deploying the stabilized-label renderer.
    output_path = _render_annotated_video(job_id)
    return {
        "job_id": job_id,
        "filename": output_path.name,
        "url": f"/api/v1/jobs/{job_id}/annotated-video",
        "size_bytes": output_path.stat().st_size,
    }


@app.get("/api/v1/jobs/{job_id}/annotated-video")
def get_annotated_video(job_id: str) -> FileResponse:
    output_path = ROOT / "rendered" / f"{job_id}_annotated.mp4"
    if not output_path.exists():
        raise HTTPException(404, "Annotated video has not been generated yet.")
    # One-time upgrade for MP4s rendered by older versions with browser-incompatible mp4v.
    marker = output_path.with_suffix(".h264-ready")
    if not marker.exists():
        _render_annotated_video(job_id)
    return FileResponse(
        output_path,
        media_type="video/mp4",
        headers={
            "Content-Disposition": f'inline; filename="{output_path.name}"',
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/v1/jobs/{job_id}/detections")
def job_detections(job_id: str, limit: int = 500, offset: int = 0) -> dict[str, Any]:
    if limit < 1 or limit > 5000 or offset < 0:
        raise HTTPException(422, "limit must be 1-5000 and offset must be non-negative.")
    with db() as con:
        job = con.execute("SELECT filename, status FROM jobs WHERE id=?", (job_id,)).fetchone()
        if job is None:
            raise HTTPException(404, "Job not found.")
        total = con.execute("SELECT COUNT(*) FROM detections WHERE job_id=?", (job_id,)).fetchone()[0]
        # Track labels require the complete job history, not only this page.
        all_rows = con.execute("""
        SELECT track_id, object_type, class_name, confidence
        FROM detections WHERE job_id=?
        """, (job_id,)).fetchall()
        rows = con.execute("""
        SELECT frame, timestamp_sec, track_id, class_id, object_type, class_name, confidence, x1, y1, x2, y2
        FROM detections WHERE job_id=? ORDER BY frame, id LIMIT ? OFFSET ?
        """, (job_id, limit, offset)).fetchall()
    labels = build_track_labels(all_rows, str(job["filename"]))
    items = []
    for row in rows:
        item = dict(row)
        item["original_class"] = item["class_name"]
        track_id = item["track_id"]
        key = (str(item["object_type"]), int(track_id)) if track_id is not None else None
        stable = labels.get(key, {}) if key is not None else {}
        item["stable_class"] = stable.get("stable_class", item["class_name"])
        item["vehicle_category"] = stable.get("display_class", item["class_name"])
        item["class_consistency"] = stable.get("class_consistency", 1.0)
        item["verification_status"] = stable.get("verification_status", "untracked")
        items.append(item)
    return {"job_id": job_id, "total": total, "limit": limit, "offset": offset, "items": items}


@app.get("/api/v1/jobs")
def list_jobs(limit: int = 50) -> dict[str, Any]:
    """Return recent persisted processing jobs for the dashboard."""
    if limit < 1 or limit > 200:
        raise HTTPException(422, "limit must be between 1 and 200.")
    with db() as con:
        rows = con.execute(
            """SELECT id, filename, status, created_at, completed_at,
                      total_frames, processed_frames, detection_count, error, camera_id
               FROM jobs ORDER BY created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["annotated_video_ready"] = (ROOT / "rendered" / f"{item['id']}_annotated.mp4").is_file()
        items.append(item)
    return {"total": len(items), "items": items}


@app.websocket("/ws/jobs/{job_id}")
async def job_updates(websocket: WebSocket, job_id: str) -> None:
    await websocket.accept()
    try:
        while True:
            with _jobs_lock:
                job = _jobs.get(job_id)
            if job is None:
                await websocket.send_json({"error": "Job not found"})
                return
            await websocket.send_json({k: v for k, v in job.items() if k != "video_path"})
            if job["status"] in {"completed", "failed", "cancelled"}:
                return
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        return
