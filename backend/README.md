# VISIONNEX Backend — Current Prototype

VISIONNEX is a unified AI framework for **cross-camera tracking, event intelligence and evidence retrieval**. The backend must be developed against the complete approved synopsis, not as a vehicle-detection-only application.

**Implementation contract:** [Synopsis alignment and milestone plan](SYNOPSIS_ALIGNMENT.md). That document maps every synopsis capability to implementation status, acceptance criteria, datasets and evaluation metrics. Read it before adding backend modules.

## Current prototype (not the complete synopsis)

This service accepts an authorized video file, decodes it with OpenCV, runs the VISIONNEX hybrid detector (UVH-26 DAMO-YOLO-L vehicle stream + YOLO26x person/traffic-light stream), uses independent ByteTrack states, and stores typed frame-level detections in SQLite.

Implemented prototype endpoints:
- `GET /health` — service health
- `GET /api/v1/models` — configured model/tracker settings
- `POST /api/v1/videos` — upload and enqueue a video
- `GET /api/v1/jobs/{job_id}` — inference job status
- `GET /api/v1/jobs/{job_id}/detections` — paginated detections
- `WS /ws/jobs/{job_id}` — job progress updates

## Explicit limitations

The hybrid detector handles vehicle, person and traffic-light object detection only. It does **not** yet implement camera registration/geo-tagging, crowd analytics, cross-camera Re-ID, ANPR/OCR, traffic-flow/congestion analytics, event intelligence, intelligent search, evidence clip retrieval, PostgreSQL/PostGIS, or the complete police dashboard workflow.

ByteTrack IDs are local to one processing job. They are not global identities and must not be presented as cross-camera matches. Detection records alone are not an evidence-retrieval system.

SQLite and FastAPI BackgroundTasks are prototype choices only. The aligned roadmap specifies migration to PostgreSQL/PostGIS and a worker/queue architecture for multi-camera operation.

## Requirements

- Python 3.10–3.12 recommended
- For GPU inference, install the PyTorch build matching the runtime CUDA version before installing the remaining requirements.
- YOLO26x weights may download on first inference. Keep weights and the UVH-26 engine outside Git.
- The UVH-26 DAMO .pth checkpoint is not directly loadable by Ultralytics. Export it to an Ultralytics-compatible end-to-end ONNX/TensorRT engine and configure VISIONNEX_VEHICLE_MODEL. See [hybrid detection architecture](../docs/hybrid_detection_architecture.md).

## Setup (from repository root)

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r backend/requirements.txt
# Copy backend/.env.example to backend/.env.
# Set VISIONNEX_VEHICLE_MODEL to the exported UVH-26 DAMO engine first.
uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000/docs.

## First inference test

Upload an authorized video through Swagger UI using `POST /api/v1/videos`. Poll the returned job using `GET /api/v1/jobs/{job_id}`, then retrieve detections using `GET /api/v1/jobs/{job_id}/detections`.

```bash
curl -X POST http://localhost:8000/api/v1/videos -F "file=@sample.mp4"
```

## Safety and data governance

Process only video you are authorized to use. Define access controls, retention/deletion rules and audit logging before real-world deployment. This research prototype is not a certified surveillance or evidentiary system.
