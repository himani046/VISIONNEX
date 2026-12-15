"""Optional Kaggle GPU batch API. The existing single-video/local route is untouched."""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import sys

# Ensure the repository root is importable when Uvicorn is launched with --app-dir backend.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

log = logging.getLogger("visionnex.kaggle")
router = APIRouter(prefix="/api/v1/kaggle", tags=["Kaggle GPU batches"])
ROOT = Path(os.getenv("VISIONNEX_STORAGE_DIR", "./data")).resolve()
UPLOADS = ROOT / "uploads"
DB_PATH = ROOT / "visionnex.sqlite3"
ALLOWED = {".mp4", ".avi", ".mov", ".mkv", ".m4v"}
MAX_FILE_MB = int(os.getenv("VISIONNEX_MAX_UPLOAD_MB", "500"))
MAX_BATCH_FILES = int(os.getenv("VISIONNEX_KAGGLE_MAX_BATCH_FILES", "500"))
_LOCK = threading.Lock()
_BATCHES: dict[str, dict[str, Any]] = {}


def _db():
    con = sqlite3.connect(DB_PATH, timeout=60)
    con.row_factory = sqlite3.Row
    return con


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _persist_batch(batch: dict[str, Any]) -> None:
    with _db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS kaggle_batches (
            id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL, total_videos INTEGER NOT NULL,
            completed_videos INTEGER NOT NULL DEFAULT 0, failed_videos INTEGER NOT NULL DEFAULT 0,
            current_chunk INTEGER NOT NULL DEFAULT 0, total_chunks INTEGER NOT NULL DEFAULT 0,
            error TEXT
        )""")
        con.execute("""INSERT OR REPLACE INTO kaggle_batches
        (id,status,created_at,updated_at,total_videos,completed_videos,failed_videos,current_chunk,total_chunks,error)
        VALUES (:id,:status,:created_at,:updated_at,:total_videos,:completed_videos,:failed_videos,:current_chunk,:total_chunks,:error)""", batch)


def _snapshot(batch_id: str) -> dict[str, Any]:
    with _LOCK:
        value = _BATCHES.get(batch_id)
        if value:
            return dict(value)
    with _db() as con:
        row = con.execute("SELECT * FROM kaggle_batches WHERE id=?", (batch_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Kaggle batch not found.")
    return dict(row)


def _set_batch(batch_id: str, **changes: Any) -> dict[str, Any]:
    with _LOCK:
        batch = _BATCHES[batch_id]
        batch.update(changes)
        batch["updated_at"] = _now()
        snapshot = dict(batch)
    _persist_batch(snapshot)
    return snapshot


def _import_chunk(output_dir: Path, job_map: dict[str, str]) -> tuple[int, int]:
    status_path = output_dir / "results" / "video_status.jsonl"
    detections_path = output_dir / "results" / "detections.jsonl"
    completed = failed = 0
    statuses: dict[str, dict] = {}
    if status_path.exists():
        for line in status_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                statuses[row["video_id"]] = row
    with _db() as con:
        for video_id, status in statuses.items():
            job_id = job_map[video_id]
            state = status.get("status", "failed")
            completed += state == "completed"
            failed += state == "failed"
            con.execute("""UPDATE jobs SET status=?, total_frames=?, processed_frames=?,
                detection_count=?, error=?, completed_at=? WHERE id=?""",
                (state, status.get("total_frames", 0), status.get("processed_frames", 0),
                 status.get("detection_count", 0), status.get("error"), _now(), job_id))
        if detections_path.exists():
            rows = []
            for line in detections_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                job_id = job_map[item["video_id"]]
                rows.append((job_id, item["frame"], item["timestamp_sec"], item.get("track_id"),
                    item["class_id"], item["object_type"], item["class_name"], item["confidence"],
                    item["x1"], item["y1"], item["x2"], item["y2"]))
                if len(rows) >= 2000:
                    con.executemany("""INSERT INTO detections
                    (job_id,frame,timestamp_sec,track_id,class_id,object_type,class_name,confidence,x1,y1,x2,y2)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
                    rows.clear()
            if rows:
                con.executemany("""INSERT INTO detections
                (job_id,frame,timestamp_sec,track_id,class_id,object_type,class_name,confidence,x1,y1,x2,y2)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
    return completed, failed


def run_kaggle_batch(batch_id: str, videos: list[dict], job_map: dict[str, str]) -> None:
    try:
        from kaggle_worker.controller import KaggleBatchController
        controller = KaggleBatchController()
        chunk_size = controller.chunk_size
        total_chunks = (len(videos) + chunk_size - 1) // chunk_size
        _set_batch(batch_id, status="processing", total_chunks=total_chunks)
        total_completed = total_failed = 0
        for index in range(total_chunks):
            chunk = videos[index * chunk_size:(index + 1) * chunk_size]
            _set_batch(batch_id, current_chunk=index + 1)
            output = controller.submit_chunk(batch_id, index + 1, chunk)
            completed, failed = _import_chunk(output, job_map)
            total_completed += completed
            total_failed += failed
            _set_batch(batch_id, completed_videos=total_completed, failed_videos=total_failed)
        final_status = "completed" if total_failed == 0 else ("partial" if total_completed else "failed")
        _set_batch(batch_id, status=final_status)
    except Exception as exc:
        log.exception("Kaggle batch %s failed", batch_id)
        _set_batch(batch_id, status="failed", error=str(exc))


@router.post("/batches", status_code=202)
async def create_batch(background: BackgroundTasks, files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(400, "Select at least one video.")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(413, f"Maximum batch size is {MAX_BATCH_FILES} videos.")
    batch_id = str(uuid.uuid4())
    batch_dir = UPLOADS / "kaggle" / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    videos: list[dict] = []
    job_map: dict[str, str] = {}
    try:
        for upload in files:
            filename = Path(upload.filename or "").name
            suffix = Path(filename).suffix.lower()
            if suffix not in ALLOWED:
                raise HTTPException(415, f"Unsupported video format: {filename}")
            video_id = str(uuid.uuid4())
            job_id = str(uuid.uuid4())
            destination = batch_dir / f"{video_id}{suffix}"
            size = 0
            with destination.open("wb") as target:
                while chunk := await upload.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_FILE_MB * 1024 * 1024:
                        raise HTTPException(413, f"{filename} exceeds {MAX_FILE_MB} MB.")
                    target.write(chunk)
            videos.append({"video_id": video_id, "job_id": job_id, "filename": filename, "path": str(destination)})
            job_map[video_id] = job_id
            with _db() as con:
                con.execute("""INSERT INTO jobs
                (id,filename,status,created_at,completed_at,total_frames,processed_frames,detection_count,error)
                VALUES (?,?,?, ?,NULL,0,0,0,NULL)""",
                (job_id, filename, "queued", _now()))
    except Exception:
        for upload in files:
            await upload.close()
        raise
    finally:
        for upload in files:
            await upload.close()

    chunk_size = max(1, int(os.getenv("VISIONNEX_KAGGLE_BATCH_SIZE", "10")))
    batch = {"id": batch_id, "status": "queued", "created_at": _now(), "updated_at": _now(),
        "total_videos": len(videos), "completed_videos": 0, "failed_videos": 0,
        "current_chunk": 0, "total_chunks": (len(videos) + chunk_size - 1) // chunk_size, "error": None}
    with _LOCK:
        _BATCHES[batch_id] = batch
    _persist_batch(batch)
    background.add_task(run_kaggle_batch, batch_id, videos, job_map)
    return {"batch_id": batch_id, **batch, "message": "Batch accepted. Videos will be processed sequentially in Kaggle GPU chunks."}


@router.get("/batches/{batch_id}")
def batch_status(batch_id: str) -> dict[str, Any]:
    return _snapshot(batch_id)


@router.get("/batches")
def list_batches(limit: int = 20) -> dict[str, Any]:
    if limit < 1 or limit > 100:
        raise HTTPException(422, "limit must be between 1 and 100.")
    with _db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS kaggle_batches (
            id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL, total_videos INTEGER NOT NULL,
            completed_videos INTEGER NOT NULL DEFAULT 0, failed_videos INTEGER NOT NULL DEFAULT 0,
            current_chunk INTEGER NOT NULL DEFAULT 0, total_chunks INTEGER NOT NULL DEFAULT 0, error TEXT)""")
        rows = con.execute("SELECT * FROM kaggle_batches ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return {"items": [dict(row) for row in rows]}
