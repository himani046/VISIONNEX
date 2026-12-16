"""Portal workflows for VISIONNEX: camera-owner submissions and police analytics.

This module deliberately keeps camera-owner submissions separate from the
approved camera registry. Configure VISIONNEX_POLICE_API_KEY before exposing
the police endpoints. This API-key gate is a prototype control; deploy behind
HTTPS and replace it with institutional SSO/OIDC and per-user RBAC.
"""
from __future__ import annotations
import os, sqlite3, uuid, hashlib, json
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from typing import Optional
from fastapi import APIRouter, HTTPException, Header, Query
from pydantic import BaseModel, Field

ROOT = Path(os.getenv("VISIONNEX_STORAGE_DIR", "./data")).resolve()
DB_PATH = ROOT / "visionnex.sqlite3"
router = APIRouter(prefix="/api/v1/portal", tags=["Owner and Police Portals"])

@contextmanager
def conn():
    c=sqlite3.connect(DB_PATH, timeout=30); c.row_factory=sqlite3.Row
    try:
        yield c; c.commit()
    except Exception:
        c.rollback(); raise
    finally: c.close()

def init_portal_tables():
    with conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS camera_submissions(
          id TEXT PRIMARY KEY, owner_name TEXT NOT NULL, owner_email TEXT NOT NULL,
          name TEXT NOT NULL, location TEXT NOT NULL, latitude REAL NOT NULL,
          longitude REAL NOT NULL, source_type TEXT NOT NULL, source_url TEXT,
          consent INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING',
          review_note TEXT, created_at TEXT NOT NULL, reviewed_at TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS anpr_records(
          id TEXT PRIMARY KEY, job_id TEXT, camera_id TEXT, plate_text TEXT NOT NULL,
          confidence REAL NOT NULL, timestamp_sec REAL, frame INTEGER,
          snapshot_path TEXT, review_status TEXT NOT NULL DEFAULT 'NEEDS_REVIEW',
          created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS access_audit(
          id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
          resource_type TEXT NOT NULL, resource_id TEXT, created_at TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_anpr_plate ON anpr_records(plate_text)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_anpr_camera ON anpr_records(camera_id,created_at)")

def audit(actor, action, resource_type, resource_id=None):
    with conn() as c:
        c.execute("INSERT INTO access_audit VALUES(?,?,?,?,?,?)",
          (str(uuid.uuid4()),actor,action,resource_type,resource_id,datetime.now(timezone.utc).isoformat()))

def police_guard(x_police_key: Optional[str]):
    expected=os.getenv("VISIONNEX_POLICE_API_KEY","")
    if not expected:
        raise HTTPException(503,"Police API is disabled. Configure VISIONNEX_POLICE_API_KEY.")
    if not x_police_key or not hashlib.sha256(x_police_key.encode()).digest()==hashlib.sha256(expected.encode()).digest():
        raise HTTPException(401,"Police portal authentication required.")

class CameraSubmission(BaseModel):
    owner_name: str=Field(min_length=2,max_length=120)
    owner_email: str=Field(min_length=5,max_length=254)
    name: str=Field(min_length=2,max_length=120)
    location: str=Field(min_length=2,max_length=200)
    latitude: float=Field(ge=-90,le=90)
    longitude: float=Field(ge=-180,le=180)
    source_type: str=Field(default="UPLOAD",pattern="^(UPLOAD|RTSP|ONVIF)$")
    source_url: Optional[str]=Field(default=None,max_length=1000)
    consent: bool

class ReviewSubmission(BaseModel):
    decision: str=Field(pattern="^(APPROVE|REJECT)$")
    review_note: str=Field(default="",max_length=500)

class PlateRecord(BaseModel):
    job_id: Optional[str]=None
    camera_id: Optional[str]=None
    plate_text: str=Field(min_length=3,max_length=20)
    confidence: float=Field(ge=0,le=1)
    timestamp_sec: Optional[float]=Field(default=None,ge=0)
    frame: Optional[int]=Field(default=None,ge=0)
    snapshot_path: Optional[str]=Field(default=None,max_length=500)

@router.on_event("startup")
def startup(): init_portal_tables()

@router.post("/camera-submissions",status_code=201)
def submit_camera(p: CameraSubmission):
    if not p.consent: raise HTTPException(400,"Owner consent is required.")
    if p.source_type in {"RTSP","ONVIF"} and not p.source_url:
        raise HTTPException(400,"A camera source URL is required for RTSP/ONVIF submissions.")
    # Source credentials must be injected via a secret manager in production.
    sid="SUB-"+uuid.uuid4().hex[:10].upper(); now=datetime.now(timezone.utc).isoformat()
    with conn() as c:
        c.execute("""INSERT INTO camera_submissions
          (id,owner_name,owner_email,name,location,latitude,longitude,source_type,source_url,consent,status,created_at)
          VALUES(?,?,?,?,?,?,?,?,?,1,'PENDING',?)""",
          (sid,p.owner_name,p.owner_email,p.name,p.location,p.latitude,p.longitude,p.source_type,p.source_url,now))
    return {"id":sid,"status":"PENDING","created_at":now,"message":"Submission received; camera is not accessible until approved."}

@router.get("/camera-submissions")
def list_submissions(x_police_key: Optional[str]=Header(default=None)):
    police_guard(x_police_key)
    with conn() as c: rows=c.execute("SELECT id,owner_name,owner_email,name,location,latitude,longitude,source_type,status,review_note,created_at FROM camera_submissions ORDER BY created_at DESC").fetchall()
    audit("police","LIST_CAMERA_SUBMISSIONS","camera_submission")
    return {"items":[dict(r) for r in rows]}

@router.post("/camera-submissions/{submission_id}/review")
def review_submission(submission_id: str,p: ReviewSubmission,x_police_key: Optional[str]=Header(default=None)):
    police_guard(x_police_key); now=datetime.now(timezone.utc).isoformat()
    with conn() as c:
        row=c.execute("SELECT * FROM camera_submissions WHERE id=?",(submission_id,)).fetchone()
        if not row: raise HTTPException(404,"Submission not found.")
        if row["status"]!="PENDING": raise HTTPException(409,"Submission has already been reviewed.")
        status="APPROVED" if p.decision=="APPROVE" else "REJECTED"
        c.execute("UPDATE camera_submissions SET status=?,review_note=?,reviewed_at=? WHERE id=?",(status,p.review_note,now,submission_id))
        camera_id=None
        if status=="APPROVED":
            camera_id="CAM-"+uuid.uuid4().hex[:8].upper()
            c.execute("INSERT INTO cameras(id,name,location,latitude,longitude,status,created_at) VALUES(?,?,?,?,?,'STANDBY',?)",
              (camera_id,row["name"],row["location"],row["latitude"],row["longitude"],now))
    audit("police","REVIEW_CAMERA_SUBMISSION","camera_submission",submission_id)
    return {"id":submission_id,"status":status,"camera_id":camera_id,"reviewed_at":now}

@router.get("/crowd")
def crowd_analytics(job_id: Optional[str]=None,camera_id: Optional[str]=None,
                    x_police_key: Optional[str]=Header(default=None)):
    police_guard(x_police_key)
    clauses=["d.object_type='person'"]; vals=[]
    if job_id: clauses.append("d.job_id=?"); vals.append(job_id)
    if camera_id: clauses.append("j.camera_id=?"); vals.append(camera_id)
    where=" AND ".join(clauses)
    with conn() as c:
        rows=c.execute(f"""SELECT d.job_id,j.camera_id,d.frame,d.timestamp_sec,COUNT(*) people
          FROM detections d LEFT JOIN jobs j ON j.id=d.job_id WHERE {where}
          GROUP BY d.job_id,j.camera_id,d.frame,d.timestamp_sec ORDER BY d.timestamp_sec LIMIT 5000""",vals).fetchall()
    audit("police","VIEW_CROWD_ANALYTICS","analytics",job_id or camera_id)
    return {"items":[dict(r) for r in rows],"method":"person detections grouped per processed frame",
      "warning":"Counts are detector observations, not calibrated people-per-square-metre density. Avoid comparing cameras without calibration and consistent frame sampling."}

@router.get("/anpr")
def list_anpr(camera_id: Optional[str]=None,plate_text: Optional[str]=None,
              limit:int=Query(200,ge=1,le=1000),x_police_key: Optional[str]=Header(default=None)):
    police_guard(x_police_key); clauses=["1=1"]; vals=[]
    if camera_id: clauses.append("camera_id=?"); vals.append(camera_id)
    if plate_text: clauses.append("plate_text LIKE ?"); vals.append("%"+plate_text.upper()+"%")
    with conn() as c:
        rows=c.execute("SELECT * FROM anpr_records WHERE "+" AND ".join(clauses)+" ORDER BY created_at DESC LIMIT ?",[*vals,limit]).fetchall()
    audit("police","SEARCH_ANPR_RECORDS","anpr")
    return {"items":[dict(r) for r in rows],"total":len(rows)}

@router.post("/anpr/records",status_code=201)
def add_anpr_record(p: PlateRecord,x_police_key: Optional[str]=Header(default=None)):
    police_guard(x_police_key); rid="PLT-"+uuid.uuid4().hex[:10].upper(); now=datetime.now(timezone.utc).isoformat()
    if p.camera_id:
        with conn() as c:
            if not c.execute("SELECT 1 FROM cameras WHERE id=?",(p.camera_id,)).fetchone(): raise HTTPException(404,"Camera not found.")
    with conn() as c:
        c.execute("INSERT INTO anpr_records VALUES(?,?,?,?,?,?,?,?,?,?)",
          (rid,p.job_id,p.camera_id,p.plate_text.upper(),p.confidence,p.timestamp_sec,p.frame,p.snapshot_path,"NEEDS_REVIEW",now))
    audit("police","ADD_ANPR_RECORD","anpr",rid)
    return {"id":rid,"status":"NEEDS_REVIEW","created_at":now}

@router.get("/retrieval")
def intelligent_retrieval(camera_id: Optional[str]=None,job_id: Optional[str]=None,
    object_type: Optional[str]=None,class_name: Optional[str]=None,track_id: Optional[int]=None,
    start_sec: Optional[float]=Query(None,ge=0),end_sec: Optional[float]=Query(None,ge=0),
    min_confidence: float=Query(0,ge=0,le=1),limit:int=Query(200,ge=1,le=1000),
    x_police_key: Optional[str]=Header(default=None)):
    police_guard(x_police_key)
    if start_sec is not None and end_sec is not None and end_sec<start_sec: raise HTTPException(400,"end_sec must be >= start_sec.")
    clauses=["d.confidence>=?"]; vals=[min_confidence]
    for col,val in [("d.job_id",job_id),("d.object_type",object_type),("d.class_name",class_name),("d.track_id",track_id),("j.camera_id",camera_id)]:
        if val is not None: clauses.append(col+"=?"); vals.append(val)
    if start_sec is not None: clauses.append("d.timestamp_sec>=?"); vals.append(start_sec)
    if end_sec is not None: clauses.append("d.timestamp_sec<=?"); vals.append(end_sec)
    with conn() as c:
        rows=c.execute(f"""SELECT d.*,j.filename,j.camera_id FROM detections d
          LEFT JOIN jobs j ON j.id=d.job_id WHERE {' AND '.join(clauses)}
          ORDER BY d.timestamp_sec DESC LIMIT ?""",[*vals,limit]).fetchall()
    audit("police","SEARCH_VIDEO_OBSERVATIONS","retrieval",job_id or camera_id)
    return {"items":[dict(r) for r in rows],"total":len(rows),
      "note":"Results identify processed observations. Open the associated job footage to review context; they are not cross-camera identities."}

@router.get("/audit")
def audit_log(limit:int=Query(100,ge=1,le=1000),x_police_key: Optional[str]=Header(default=None)):
    police_guard(x_police_key)
    with conn() as c: rows=c.execute("SELECT * FROM access_audit ORDER BY created_at DESC LIMIT ?",(limit,)).fetchall()
    return {"items":[dict(r) for r in rows]}
