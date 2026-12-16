"""Optional Indian ANPR adapter for authorized VISIONNEX video jobs.

Runs subash9940/indian-number-plate-recognition as a separate process. The
upstream model and its dependencies are not loaded by the hybrid detector.
The upstream CSV contains video-local plate track IDs, NOT true cross-camera
identities or frame timestamps. Exact plate matches are review candidates.
"""
from __future__ import annotations

import csv
import os
import re
import sqlite3
import subprocess
import sys
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

router = APIRouter(prefix="/api/v1/anpr", tags=["Indian plate recognition"])
ROOT = Path(os.getenv("VISIONNEX_STORAGE_DIR", "./data")).resolve()
DB_PATH = ROOT / "visionnex.sqlite3"
OUTPUT = ROOT / "anpr"
PLATE_PATTERN = re.compile(r"^[A-Z0-9]{4,15}$")
RUN_LOCK = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection():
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


def initialize_anpr_tables() -> None:
    with connection() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS anpr_runs (
                job_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                error TEXT
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS anpr_observations (
                job_id TEXT NOT NULL,
                track_id INTEGER NOT NULL,
                plate_text TEXT NOT NULL,
                valid_format INTEGER NOT NULL,
                votes INTEGER NOT NULL,
                confidence REAL NOT NULL,
                PRIMARY KEY (job_id, track_id)
            )
        """)
        con.execute("CREATE INDEX IF NOT EXISTS idx_anpr_plate ON anpr_observations(plate_text)")


@router.on_event("startup")
def on_startup() -> None:
    initialize_anpr_tables()


def normalized_plate(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def parse_upstream_csv(path: Path) -> list[dict]:
    """Validate upstream output before publishing any observations."""
    rows = []
    if not path.is_file():
        return rows
    with path.open(newline="", encoding="utf-8-sig") as stream:
        for item in csv.DictReader(stream):
            plate = normalized_plate(item["plate_text"])
            if not PLATE_PATTERN.fullmatch(plate):
                continue
            rows.append({
                "track_id": int(item["track_id"]),
                "plate_text": plate,
                "valid_format": int(item["valid_format"]) == 1,
                "votes": int(item["votes"]),
                "confidence": float(item["confidence"]),
            })
    return rows


def resolve_video(job: sqlite3.Row) -> Path | None:
    source = job["source_path"]
    if source:
        path = Path(source).resolve()
        if path.is_file():
            return path
    uploads = ROOT / "uploads"
    candidates = list(uploads.glob(f"{job['id']}.*"))
    return candidates[0] if candidates else None


def run_anpr(job_id: str, video: str) -> None:
    """Run optional upstream CLI; failure never changes the original job."""
    with RUN_LOCK:
        with connection() as con:
            con.execute("UPDATE anpr_runs SET status='processing' WHERE job_id=?", (job_id,))
        try:
            script = Path(os.getenv(
                "VISIONNEX_ANPR_SCRIPT",
                "./third_party/indian-number-plate-recognition/anpr.py",
            )).resolve()
            if not script.is_file():
                raise RuntimeError(
                    f"Indian ANPR script missing at {script}. "
                    "Clone subash9940/indian-number-plate-recognition into "
                    "third_party/indian-number-plate-recognition and install optional requirements."
                )
            OUTPUT.mkdir(parents=True, exist_ok=True)
            csv_path = OUTPUT / f"{job_id}_plates.csv"
            video_out = OUTPUT / f"{job_id}_plates.mp4"
            csv_path.unlink(missing_ok=True)
            args = [
                sys.executable, str(script),
                "--video", video, "--out", str(video_out), "--csv", str(csv_path),
                "--ocr-every", str(int(os.getenv("VISIONNEX_ANPR_OCR_EVERY", "5"))),
            ]
            weights = os.getenv("VISIONNEX_ANPR_WEIGHTS_DIR", "").strip()
            if weights:
                args += ["--weights-dir", str(Path(weights).resolve())]
            proc = subprocess.run(
                args, cwd=str(script.parent), capture_output=True, text=True,
                timeout=int(os.getenv("VISIONNEX_ANPR_TIMEOUT_SEC", "7200")),
                check=False,
            )
            if proc.returncode:
                raise RuntimeError(
                    "Upstream Indian ANPR failed: "
                    + (proc.stderr or proc.stdout or "unknown error")[-1400:]
                )
            if not csv_path.is_file() and "No plates read." not in proc.stdout:
                raise RuntimeError("ANPR completed without a results CSV or no-plates message.")
            readings = parse_upstream_csv(csv_path)
            with connection() as con:
                con.execute("DELETE FROM anpr_observations WHERE job_id=?", (job_id,))
                con.executemany(
                    """INSERT INTO anpr_observations
                       (job_id, track_id, plate_text, valid_format, votes, confidence)
                       VALUES (:job_id, :track_id, :plate_text, :valid_format, :votes, :confidence)""",
                    [{"job_id": job_id, **item} for item in readings],
                )
                con.execute(
                    """UPDATE anpr_runs SET status='completed', completed_at=?, error=NULL
                       WHERE job_id=?""",
                    (now(), job_id),
                )
        except Exception as exc:
            with connection() as con:
                con.execute(
                    """UPDATE anpr_runs SET status='failed', completed_at=?, error=?
                       WHERE job_id=?""",
                    (now(), str(exc)[:1500], job_id),
                )


@router.post("/jobs/{job_id}/run", status_code=202)
def start_job(job_id: str, background: BackgroundTasks) -> dict:
    """Process an existing completed local/Kaggle job on the API host."""
    with connection() as con:
        job = con.execute(
            "SELECT id, filename, status, source_path FROM jobs WHERE id=?", (job_id,)
        ).fetchone()
        if job is None:
            raise HTTPException(404, "Video job not found.")
        if job["status"] != "completed":
            raise HTTPException(409, "Complete video processing before starting ANPR.")
        video = resolve_video(job)
        if video is None:
            raise HTTPException(
                404, "Original video is unavailable on the API host. "
                "ANPR requires the source video, not only the rendered detections."
            )
        run = con.execute("SELECT status FROM anpr_runs WHERE job_id=?", (job_id,)).fetchone()
        if run is not None and run["status"] in ("queued", "processing"):
            raise HTTPException(409, "ANPR is already running for this job.")
        con.execute(
            """INSERT INTO anpr_runs (job_id,status,started_at,completed_at,error)
               VALUES (?,'queued',?,NULL,NULL)
               ON CONFLICT(job_id) DO UPDATE SET
                 status='queued', started_at=excluded.started_at,
                 completed_at=NULL, error=NULL""",
            (job_id, now()),
        )
    background.add_task(run_anpr, job_id, str(video))
    return {"job_id": job_id, "status": "queued",
            "note": "Independent optional ANPR pass; original detections and annotated video are unchanged."}


@router.get("/jobs/{job_id}")
def job_results(job_id: str) -> dict:
    with connection() as con:
        job = con.execute(
            "SELECT id, filename, camera_id FROM jobs WHERE id=?", (job_id,)
        ).fetchone()
        if job is None:
            raise HTTPException(404, "Video job not found.")
        run = con.execute("SELECT * FROM anpr_runs WHERE job_id=?", (job_id,)).fetchone()
        observations = con.execute(
            """SELECT track_id,plate_text,valid_format,votes,confidence
               FROM anpr_observations WHERE job_id=? ORDER BY votes DESC, confidence DESC""",
            (job_id,),
        ).fetchall()
    return {
        "job_id": job_id,
        "filename": job["filename"],
        "camera_id": job["camera_id"],
        "status": run["status"] if run else "not_started",
        "started_at": run["started_at"] if run else None,
        "completed_at": run["completed_at"] if run else None,
        "error": run["error"] if run else None,
        "items": [dict(r) for r in observations],
        "note": "Plate predictions require human review; track IDs are video-local.",
    }


@router.get("/plates")
def search_plates(
    plate_text: str = Query(..., min_length=4, max_length=20),
    limit: int = Query(100, ge=1, le=500),
) -> dict:
    """Exact plate-text matches across uploaded jobs/cameras, NOT verified identities."""
    plate = normalized_plate(plate_text)
    if not PLATE_PATTERN.fullmatch(plate):
        raise HTTPException(422, "Provide an alphanumeric plate, 4–15 characters.")
    with connection() as con:
        rows = con.execute(
            """SELECT o.job_id, o.track_id, o.plate_text, o.valid_format, o.votes,
                      o.confidence, j.filename, j.camera_id,
                      c.name AS camera_name, c.location AS camera_location
               FROM anpr_observations AS o
               JOIN jobs AS j ON j.id=o.job_id
               LEFT JOIN cameras AS c ON c.id=j.camera_id
               WHERE o.plate_text=? AND o.valid_format=1
               ORDER BY o.votes DESC, o.confidence DESC LIMIT ?""",
            (plate, limit),
        ).fetchall()
    return {
        "plate_text": plate, "total_returned": len(rows),
        "items": [dict(r) for r in rows],
        "note": "Unverified OCR matches only. Video-local track IDs and upload ordering "
                "cannot establish a real-world cross-camera journey or passage time.",
    }
