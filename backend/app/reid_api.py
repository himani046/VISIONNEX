"""Reviewable cross-camera Re-ID prototype for VISIONNEX.

This first version uses ImageNet-pretrained ResNet-50 appearance descriptors to
rank candidate matches. It is NOT a vehicle/person Re-ID-trained network.
Candidates are never linked automatically: an operator must confirm a match.
"""
from __future__ import annotations

import os
import sqlite3
import uuid
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
import torch
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from torchvision.models import ResNet50_Weights, resnet50

from app.portal_api import police_guard

ROOT = Path(os.getenv("VISIONNEX_STORAGE_DIR", "./data")).resolve()
DB_PATH = ROOT / "visionnex.sqlite3"
router = APIRouter(prefix="/api/v1/reid", tags=["Cross-camera Re-ID"])
_model = None
_device = "cuda" if torch.cuda.is_available() else "cpu"


@contextmanager
def conn():
    db = sqlite3.connect(DB_PATH, timeout=60)
    db.row_factory = sqlite3.Row
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_reid_tables():
    with conn() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS reid_links (
            id TEXT PRIMARY KEY,
            global_id TEXT NOT NULL,
            object_type TEXT NOT NULL,
            job_id TEXT NOT NULL,
            camera_id TEXT NOT NULL,
            local_track_id INTEGER NOT NULL,
            confirmed_by TEXT NOT NULL,
            confirmed_at TEXT NOT NULL,
            UNIQUE(object_type, job_id, local_track_id)
        )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_reid_global ON reid_links(global_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_reid_camera ON reid_links(camera_id, object_type)")


@router.on_event("startup")
def startup():
    init_reid_tables()


def get_embedding_model():
    global _model
    if _model is None:
        try:
            weights = ResNet50_Weights.DEFAULT
            network = resnet50(weights=weights)
        except Exception as exc:
            raise HTTPException(
                503,
                "Re-ID feature model weights are not cached and could not be downloaded. "
                "Allow the backend to download torchvision ResNet-50 weights once, then retry. "
                f"Details: {exc}",
            ) from exc
        network.fc = torch.nn.Identity()
        network.eval().to(_device)
        _model = (network, weights.transforms())
    return _model


def embed_crops(crops: list[np.ndarray]) -> np.ndarray:
    if not crops:
        raise ValueError("No usable object crops were found.")
    network, transform = get_embedding_model()
    tensors = []
    for crop in crops:
        if crop is None or crop.size == 0:
            continue
        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        from PIL import Image
        tensors.append(transform(Image.fromarray(rgb)))
    if not tensors:
        raise ValueError("All selected object crops were empty.")
    batch = torch.stack(tensors).to(_device)
    with torch.inference_mode():
        vectors = network(batch).detach().cpu().numpy().astype(np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors / np.maximum(norms, 1e-12)
    mean = vectors.mean(axis=0)
    return mean / max(float(np.linalg.norm(mean)), 1e-12)


def load_track_embeddings(job_id: str, object_type: str, sample_count: int, max_tracks: int):
    with conn() as db:
        job = db.execute(
            "SELECT id, camera_id, filename, status, source_path, created_at FROM jobs WHERE id=?",
            (job_id,),
        ).fetchone()
        if job is None:
            raise HTTPException(404, f"Job {job_id} was not found.")
        if job["status"] != "completed":
            raise HTTPException(409, f"Job {job_id} is not completed.")
        if not job["camera_id"]:
            raise HTTPException(422, f"Job {job_id} has no camera_id; cross-camera matching requires camera assignment.")
        rows = db.execute("""
            SELECT track_id, frame, confidence, x1, y1, x2, y2
            FROM detections
            WHERE job_id=? AND object_type=? AND track_id IS NOT NULL
            ORDER BY track_id, confidence DESC
        """, (job_id, object_type)).fetchall()

    grouped = defaultdict(list)
    for row in rows:
        grouped[int(row["track_id"])].append(dict(row))
    track_ids = sorted(grouped)[:max_tracks]
    cap = cv2.VideoCapture(str(job["source_path"]))
    if not cap.isOpened():
        raise HTTPException(404, f"Original video for job {job_id} is not available on this backend.")
    result = {}
    try:
        for track_id in track_ids:
            observations = sorted(grouped[track_id], key=lambda r: r["frame"])
            if not observations:
                continue
            # Spread samples across the track's timeline, preferring high-confidence boxes.
            if len(observations) > sample_count:
                indices = np.linspace(0, len(observations) - 1, sample_count).round().astype(int)
                selected = [observations[i] for i in sorted(set(indices))]
            else:
                selected = observations
            crops = []
            for item in selected:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(item["frame"]))
                ok, frame = cap.read()
                if not ok:
                    continue
                h, w = frame.shape[:2]
                x1, y1, x2, y2 = [int(round(item[k])) for k in ("x1", "y1", "x2", "y2")]
                pad_x = max(2, int((x2 - x1) * 0.06))
                pad_y = max(2, int((y2 - y1) * 0.06))
                x1, y1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
                x2, y2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
                crop = frame[y1:y2, x1:x2]
                if crop.size and crop.shape[0] >= 12 and crop.shape[1] >= 12:
                    crops.append(crop)
            if crops:
                result[track_id] = embed_crops(crops)
    finally:
        cap.release()
    return dict(job), result


class CandidateRequest(BaseModel):
    source_job_id: str
    target_job_ids: list[str] = Field(min_length=1, max_length=10)
    object_type: Literal["vehicle", "person"]
    min_similarity: float = Field(default=0.78, ge=-1, le=1)
    sample_count: int = Field(default=5, ge=1, le=12)
    max_tracks_per_job: int = Field(default=250, ge=1, le=1000)
    top_k: int = Field(default=10, ge=1, le=100)


class ConfirmLinkRequest(BaseModel):
    object_type: Literal["vehicle", "person"]
    source_job_id: str
    source_track_id: int = Field(ge=1)
    target_job_id: str
    target_track_id: int = Field(ge=1)
    confirmed_by: str = Field(default="police-operator", min_length=2, max_length=120)


@router.post("/candidates")
def find_candidates(payload: CandidateRequest, x_police_key: str | None = Header(default=None)):
    police_guard(x_police_key)
    if payload.source_job_id in payload.target_job_ids:
        raise HTTPException(422, "Source and target jobs must be different.")
    source_job, source = load_track_embeddings(
        payload.source_job_id, payload.object_type, payload.sample_count, payload.max_tracks_per_job
    )
    matches = []
    for target_job_id in payload.target_job_ids:
        target_job, target = load_track_embeddings(
            target_job_id, payload.object_type, payload.sample_count, payload.max_tracks_per_job
        )
        if target_job["camera_id"] == source_job["camera_id"]:
            continue
        for source_track, source_vector in source.items():
            for target_track, target_vector in target.items():
                similarity = float(np.dot(source_vector, target_vector))
                if similarity >= payload.min_similarity:
                    matches.append({
                        "object_type": payload.object_type,
                        "source": {"job_id": payload.source_job_id, "camera_id": source_job["camera_id"], "local_track_id": source_track},
                        "candidate": {"job_id": target_job_id, "camera_id": target_job["camera_id"], "local_track_id": target_track},
                        "appearance_similarity": round(similarity, 5),
                        "review_required": True,
                    })
    matches.sort(key=lambda item: item["appearance_similarity"], reverse=True)
    return {
        "object_type": payload.object_type,
        "source_camera_id": source_job["camera_id"],
        "candidate_count": len(matches),
        "matches": matches[:payload.top_k],
        "method": "ImageNet-pretrained ResNet-50 crop embeddings with cosine similarity",
        "warning": "This is a candidate-ranking baseline, not a Re-ID-trained model. Similarity is not proof of identity. Confirm matches manually; temporal and camera-topology constraints are not yet applied.",
    }


@router.post("/links", status_code=201)
def confirm_link(payload: ConfirmLinkRequest, x_police_key: str | None = Header(default=None)):
    police_guard(x_police_key)
    if payload.source_job_id == payload.target_job_id:
        raise HTTPException(422, "Cross-camera links require different jobs.")
    with conn() as db:
        jobs = db.execute(
            "SELECT id, camera_id, status FROM jobs WHERE id IN (?,?)",
            (payload.source_job_id, payload.target_job_id),
        ).fetchall()
        by_id = {row["id"]: dict(row) for row in jobs}
        if len(by_id) != 2:
            raise HTTPException(404, "One or both jobs were not found.")
        a, b = by_id[payload.source_job_id], by_id[payload.target_job_id]
        if a["status"] != "completed" or b["status"] != "completed":
            raise HTTPException(409, "Both jobs must be completed.")
        if not a["camera_id"] or not b["camera_id"] or a["camera_id"] == b["camera_id"]:
            raise HTTPException(422, "Both jobs need different camera IDs.")
        for job_id, track_id in ((payload.source_job_id, payload.source_track_id), (payload.target_job_id, payload.target_track_id)):
            exists = db.execute(
                "SELECT 1 FROM detections WHERE job_id=? AND object_type=? AND track_id=? LIMIT 1",
                (job_id, payload.object_type, track_id),
            ).fetchone()
            if not exists:
                raise HTTPException(404, f"Track {track_id} was not found in job {job_id}.")

        existing = db.execute("""
            SELECT global_id FROM reid_links
            WHERE object_type=? AND ((job_id=? AND local_track_id=?) OR (job_id=? AND local_track_id=?))
        """, (payload.object_type, payload.source_job_id, payload.source_track_id, payload.target_job_id, payload.target_track_id)).fetchall()
        global_ids = list(dict.fromkeys(row["global_id"] for row in existing))
        global_id = global_ids[0] if global_ids else f"{'VEH' if payload.object_type == 'vehicle' else 'PER'}-{uuid.uuid4().hex[:10].upper()}"
        for old_id in global_ids[1:]:
            db.execute("UPDATE reid_links SET global_id=? WHERE global_id=?", (global_id, old_id))
        now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        for job_id, camera_id, track_id in (
            (payload.source_job_id, a["camera_id"], payload.source_track_id),
            (payload.target_job_id, b["camera_id"], payload.target_track_id),
        ):
            db.execute("""
                INSERT INTO reid_links(id,global_id,object_type,job_id,camera_id,local_track_id,confirmed_by,confirmed_at)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(object_type,job_id,local_track_id) DO UPDATE SET
                  global_id=excluded.global_id, confirmed_by=excluded.confirmed_by, confirmed_at=excluded.confirmed_at
            """, (str(uuid.uuid4()), global_id, payload.object_type, job_id, camera_id, track_id, payload.confirmed_by, now))
    return {"global_id": global_id, "object_type": payload.object_type, "status": "CONFIRMED", "linked_tracks": [
        {"job_id": payload.source_job_id, "camera_id": a["camera_id"], "local_track_id": payload.source_track_id},
        {"job_id": payload.target_job_id, "camera_id": b["camera_id"], "local_track_id": payload.target_track_id},
    ], "note": "Global ID is assigned only after operator confirmation."}


@router.get("/identities")
def list_identities(object_type: Literal["vehicle", "person"] | None = None, limit: int = 100,
                    x_police_key: str | None = Header(default=None)):
    police_guard(x_police_key)
    if limit < 1 or limit > 500:
        raise HTTPException(422, "limit must be between 1 and 500.")
    with conn() as db:
        sql = "SELECT * FROM reid_links"
        params = []
        if object_type:
            sql += " WHERE object_type=?"
            params.append(object_type)
        sql += " ORDER BY confirmed_at DESC LIMIT ?"
        params.append(limit)
        rows = db.execute(sql, params).fetchall()
    grouped = defaultdict(list)
    for row in rows:
        item = dict(row)
        grouped[(item["global_id"], item["object_type"])].append({
            "job_id": item["job_id"], "camera_id": item["camera_id"],
            "local_track_id": item["local_track_id"], "confirmed_at": item["confirmed_at"],
        })
    return {"identities": [
        {"global_id": gid, "object_type": kind, "tracks": tracks}
        for (gid, kind), tracks in grouped.items()
    ], "method": "operator-confirmed cross-camera track links"}
