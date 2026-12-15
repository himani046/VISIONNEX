# VISIONNEX Demo API

This milestone adds persistent demo workflows around the existing hybrid detector.
It does not modify the DAMO-YOLO, YOLO26x, NMS or ByteTrack inference code.

All endpoints are under `/api/v1`. Interactive API documentation is available at
`http://localhost:8000/docs` when the backend is running.

## Camera registry

- `GET /cameras` — list registered cameras.
- `POST /cameras` — register a camera with name, location, latitude, longitude and status.
- `PATCH /cameras/{camera_id}/status?status=ONLINE|STANDBY|OFFLINE` — update camera status.

Example camera payload:

```json
{
  "name": "Rajwada Gate",
  "location": "Indore, Madhya Pradesh, India",
  "latitude": 22.7196,
  "longitude": 75.8577,
  "status": "STANDBY"
}
```

## Analytics and search

- `GET /analytics/summary` — job, camera, event and detection-type summary; optional `job_id`.
- `GET /search` — filter detections by job, object type, class, track, confidence and video timestamp.
  Pagination uses `limit` and `offset`.

Search is over stored frame-level detections. It is not semantic video search and does not
claim a cross-camera identity.

## Event candidates and review

- `GET /events` — list event records.
- `POST /events` — manually create an event record.
- `POST /events/evaluate/{job_id}` — apply transparent per-frame person/vehicle detection-count
  thresholds to create crowd-density or traffic-volume candidates.
- `PATCH /events/{event_id}/status?status=OPEN|REVIEWED|CLOSED` — update review status.

The evaluator is a demonstration heuristic. Multiple detections in one frame are not a
calibrated crowd count, traffic-flow estimate, accident classifier or confirmed incident.
Every candidate requires human review against the source video.

## Run locally

From the repository root, start the existing API:

```bash
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

The new tables are created in the same SQLite database as video jobs and detections
(`./data/visionnex.sqlite3` by default). Set `VISIONNEX_STORAGE_DIR` to change the storage
directory for both the API and the demo modules.

## Current scope boundary

This milestone provides camera metadata, basic detection search, operational summaries and
reviewable heuristic event candidates. It does not yet provide RTSP ingestion, cross-camera
Re-ID, calibrated crowd density, accident recognition, ANPR/OCR, vector search, video clip
export, user authentication or evidentiary chain-of-custody.
