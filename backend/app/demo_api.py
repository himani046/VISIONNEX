"""SQLite-backed demo modules for VISIONNEX.

These endpoints extend the existing hybrid inference API without changing the
validated DAMO-YOLO + YOLO26x detector or its ByteTrack implementation.
Event outputs are heuristic candidates for demonstration, not verified incidents.
"""
from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1", tags=["VISIONNEX demo modules"])
ROOT = Path(os.getenv("VISIONNEX_STORAGE_DIR", "./data")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
DB_PATH = ROOT / "visionnex.sqlite3"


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


def initialize_demo_tables() -> None:
    with connection() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS cameras (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                location TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'STANDBY',
                created_at TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                job_id TEXT,
                camera_id TEXT,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                description TEXT NOT NULL,
                frame INTEGER,
                timestamp_sec REAL,
                status TEXT NOT NULL DEFAULT 'OPEN',
                created_at TEXT NOT NULL
            )
        """)
        con.execute("CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_events_job ON events(job_id)")


class CameraCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    location: str = Field(min_length=2, max_length=200)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    status: str = Field(default="STANDBY", pattern="^(ONLINE|STANDBY|OFFLINE)$")


class EventCreate(BaseModel):
    event_type: str = Field(min_length=2, max_length=80)
    severity: str = Field(default="INFO", pattern="^(INFO|WARNING|CRITICAL)$")
    description: str = Field(min_length=3, max_length=500)
    job_id: Optional[str] = None
    camera_id: Optional[str] = None
    frame: Optional[int] = Field(default=None, ge=0)
    timestamp_sec: Optional[float] = Field(default=None, ge=0)


@router.on_event("startup")
def startup_demo_tables() -> None:
    initialize_demo_tables()


@router.get("/cameras")
def list_cameras() -> dict:
    with connection() as con:
        rows = con.execute("SELECT * FROM cameras ORDER BY created_at DESC").fetchall()
    return {"total": len(rows), "items": [dict(row) for row in rows]}


@router.post("/cameras", status_code=201)
def register_camera(payload: CameraCreate) -> dict:
    camera_id = f"CAM-{uuid.uuid4().hex[:8].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()
    with connection() as con:
        con.execute(
            """INSERT INTO cameras
            (id,name,location,latitude,longitude,status,created_at)
            VALUES (?,?,?,?,?,?,?)""",
            (camera_id, payload.name, payload.location, payload.latitude,
             payload.longitude, payload.status, created_at),
        )
    return {"id": camera_id, **payload.model_dump(), "created_at": created_at}


@router.patch("/cameras/{camera_id}/status")
def update_camera_status(camera_id: str, status: str = Query(..., pattern="^(ONLINE|STANDBY|OFFLINE)$")) -> dict:
    with connection() as con:
        cur = con.execute("UPDATE cameras SET status=? WHERE id=?", (status, camera_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Camera not found")
        row = con.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone()
    return dict(row)


@router.get("/analytics/summary")
def analytics_summary(job_id: Optional[str] = None) -> dict:
    with connection() as con:
        job_filter = " WHERE job_id=?" if job_id else ""
        params = (job_id,) if job_id else ()
        totals = con.execute(
            f"SELECT object_type, COUNT(*) AS records, COUNT(DISTINCT track_id) AS tracks "
            f"FROM detections{job_filter} GROUP BY object_type", params
        ).fetchall()
        jobs = con.execute(
            "SELECT COUNT(*) AS total, SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) AS completed "
            "FROM jobs" + (" WHERE id=?" if job_id else ""), params
        ).fetchone()
        cameras = con.execute("SELECT COUNT(*) FROM cameras").fetchone()[0]
        events = con.execute("SELECT COUNT(*) FROM events WHERE status='OPEN'").fetchone()[0]
    return {
        "job_id": job_id,
        "jobs": dict(jobs),
        "registered_cameras": cameras,
        "open_events": events,
        "detections_by_type": [dict(row) for row in totals],
        "note": "Track counts are local to a video job; they are not cross-camera identities.",
    }


@router.get("/search")
def search_detections(
    job_id: Optional[str] = None,
    object_type: Optional[str] = None,
    class_name: Optional[str] = None,
    track_id: Optional[int] = None,
    min_confidence: float = Query(0, ge=0, le=1),
    start_sec: Optional[float] = Query(None, ge=0),
    end_sec: Optional[float] = Query(None, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict:
    clauses, values = ["confidence >= ?"], [min_confidence]
    for column, value in (("job_id", job_id), ("object_type", object_type),
                          ("class_name", class_name), ("track_id", track_id)):
        if value is not None:
            clauses.append(f"{column} = ?")
            values.append(value)
    if start_sec is not None:
        clauses.append("timestamp_sec >= ?")
        values.append(start_sec)
    if end_sec is not None:
        clauses.append("timestamp_sec <= ?")
        values.append(end_sec)
    where = " AND ".join(clauses)
    with connection() as con:
        total = con.execute(f"SELECT COUNT(*) FROM detections WHERE {where}", values).fetchone()[0]
        rows = con.execute(
            f"""SELECT job_id,frame,timestamp_sec,track_id,object_type,class_name,
                       confidence,x1,y1,x2,y2
                FROM detections WHERE {where}
                ORDER BY timestamp_sec, frame LIMIT ? OFFSET ?""",
            [*values, limit, offset],
        ).fetchall()
    return {"total": total, "limit": limit, "offset": offset, "items": [dict(row) for row in rows]}


@router.get("/events")
def list_events(status: Optional[str] = Query(None, pattern="^(OPEN|REVIEWED|CLOSED)$"),
                limit: int = Query(100, ge=1, le=500)) -> dict:
    with connection() as con:
        if status:
            rows = con.execute(
                "SELECT * FROM events WHERE status=? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM events ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
    return {"total": len(rows), "items": [dict(row) for row in rows]}


@router.post("/events", status_code=201)
def create_event(payload: EventCreate) -> dict:
    event_id = f"EVT-{uuid.uuid4().hex[:10].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()
    with connection() as con:
        con.execute(
            """INSERT INTO events
            (id,job_id,camera_id,event_type,severity,description,frame,timestamp_sec,status,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (event_id, payload.job_id, payload.camera_id, payload.event_type,
             payload.severity, payload.description, payload.frame,
             payload.timestamp_sec, "OPEN", created_at),
        )
    return {"id": event_id, **payload.model_dump(), "status": "OPEN",
            "created_at": created_at, "verification": "REQUIRES_HUMAN_REVIEW"}


@router.post("/events/evaluate/{job_id}")
def evaluate_demo_events(job_id: str, person_threshold: int = Query(12, ge=2, le=500),
                          vehicle_threshold: int = Query(30, ge=2, le=2000)) -> dict:
    """Generate transparent density/traffic candidates from frame detections."""
    with connection() as con:
        exists = con.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "Job not found")
        frames = con.execute(
            """SELECT frame, timestamp_sec,
                      SUM(CASE WHEN object_type='person' THEN 1 ELSE 0 END) AS people,
                      SUM(CASE WHEN object_type='vehicle' THEN 1 ELSE 0 END) AS vehicles
               FROM detections WHERE job_id=? GROUP BY frame,timestamp_sec
               HAVING people >= ? OR vehicles >= ? ORDER BY frame""",
            (job_id, person_threshold, vehicle_threshold),
        ).fetchall()
        created = []
        now = datetime.now(timezone.utc).isoformat()
        for row in frames:
            if row["people"] >= person_threshold:
                event_type, severity = "CROWD_DENSITY_CANDIDATE", "WARNING"
                description = f"{row['people']} person detections in frame; configured threshold {person_threshold}."
            else:
                event_type, severity = "TRAFFIC_VOLUME_CANDIDATE", "INFO"
                description = f"{row['vehicles']} vehicle detections in frame; configured threshold {vehicle_threshold}."
            event_id = f"EVT-{uuid.uuid4().hex[:10].upper()}"
            con.execute(
                """INSERT INTO events
                (id,job_id,event_type,severity,description,frame,timestamp_sec,status,created_at)
                VALUES (?,?,?,?,?,?,?,'OPEN',?)""",
                (event_id, job_id, event_type, severity, description,
                 row["frame"], row["timestamp_sec"], now),
            )
            created.append({"id": event_id, "event_type": event_type,
                            "frame": row["frame"], "timestamp_sec": row["timestamp_sec"],
                            "description": description})
    return {"job_id": job_id, "candidates_created": len(created), "items": created,
            "warning": "Heuristic candidates only. Detection counts are not calibrated crowd counts or confirmed incidents; review video manually."}


@router.patch("/events/{event_id}/status")
def update_event_status(event_id: str, status: str = Query(..., pattern="^(OPEN|REVIEWED|CLOSED)$")) -> dict:
    with connection() as con:
        cur = con.execute("UPDATE events SET status=? WHERE id=?", (status, event_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Event not found")
        row = con.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    return dict(row)
