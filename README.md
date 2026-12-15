# VISIONNEX

A research prototype for multi-camera vehicle tracking, traffic intelligence and video evidence retrieval.

## Repository layout

- `src/` — React + Vite command interface.
- `backend/` — FastAPI service and the first real video-inference pipeline.

## Frontend

```bash
npm install
npm run dev
```

## Backend — real video inference (Milestone 1)

Python 3.10–3.12 is recommended. From the repository root:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000/docs. Upload an authorized MP4/AVI/MOV/MKV video through `POST /api/v1/videos`. The backend runs a two-stream hybrid detector: UVH-26 DAMO-YOLO-L for Indian vehicle classes and YOLO26x for people/traffic-light objects. Each stream has independent ByteTrack state. Set `VISIONNEX_VEHICLE_MODEL` to the exported UVH-26 ONNX/TensorRT engine before inference; YOLO26x weights may download on first use. The native DAMO `.pth` checkpoint is not directly loadable by Ultralytics. See [hybrid architecture](docs/hybrid_detection_architecture.md).

Configuration: copy `backend/.env.example` to `backend/.env`. Keep downloaded weights, uploaded videos and the SQLite database out of Git.

See [backend/README.md](backend/README.md) for setup, API details and limitations.

## Implementation status

**Implemented:** video-file upload, OpenCV decoding, hybrid UVH-26 vehicle + YOLO26x person/traffic-light inference, independent ByteTrack streams, typed SQLite detection persistence, job status/progress, REST endpoints and WebSocket progress updates.

**Not implemented yet:** RTSP camera ingestion, cross-camera Re-ID, ANPR/OCR, traffic-event rules, PostgreSQL/PostGIS, vector search, authentication, audit trail and evidence chain-of-custody. Track IDs are local to one video job and must not be interpreted as cross-camera identities.

All outputs are research/demo results. Use only footage and datasets you are authorized to process; this prototype is not a certified surveillance or evidentiary system.
