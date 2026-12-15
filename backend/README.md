# VISIONNEX Backend — Milestone 1

This service accepts an authorized video file, decodes it with OpenCV, runs Ultralytics YOLO detection with persistent ByteTrack IDs, and stores frame-level detections in SQLite.

## Requirements

- Python 3.10–3.12 recommended
- For local CPU testing: install the requirements below.
- For GPU inference: install the PyTorch build that matches your CUDA runtime first, then install the remaining requirements. Colab T4 is a suitable first GPU target.
- First run downloads the configured YOLO weights (default: `yolo11n.pt`). Keep the weights outside Git.

## Setup (from repository root)

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r backend/requirements.txt
# Copy backend/.env.example to backend/.env and edit if needed
uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000/docs.

## First real inference test

Upload a video from the Swagger UI using `POST /api/v1/videos`. The response returns a `job_id`. Poll `GET /api/v1/jobs/{job_id}`, then retrieve detections from `GET /api/v1/jobs/{job_id}/detections`. Live progress is available at `ws://localhost:8000/ws/jobs/{job_id}`.

Example curl:

```bash
curl -X POST http://localhost:8000/api/v1/videos -F "file=@sample.mp4"
```

## Endpoints

- `GET /health` — service health
- `GET /api/v1/models` — configured model/tracker settings
- `POST /api/v1/videos` — upload and enqueue video processing
- `GET /api/v1/jobs/{job_id}` — inference job status/progress
- `GET /api/v1/jobs/{job_id}/detections` — paginated detection and track records
- `WS /ws/jobs/{job_id}` — one-second job progress updates

## Current scope and limitations

- YOLO model inference and ByteTrack association are real; the default weights are downloaded by Ultralytics on first use.
- Track IDs are local to one video-processing job. Cross-camera Re-ID is not implemented yet.
- ANPR/OCR, event rules, PostgreSQL/PostGIS, vector search, RTSP ingestion, user authentication and evidence chain-of-custody are not implemented yet.
- SQLite is used for the first local milestone. It is not intended as the final multi-user production database.
- Use only videos/datasets you are authorized to process. This research prototype is not a certified surveillance or evidentiary system.
