# VISIONNEX Backend — Current Prototype

VISIONNEX is a unified AI framework for cross-camera tracking, event intelligence and evidence retrieval. The backend is developed in staged milestones against backend/SYNOPSIS_ALIGNMENT.md.

## Current hybrid inference prototype

This service accepts an authorized video file, decodes it with OpenCV, runs the same two-stream detector used in the Colab experiments, tracks vehicles and people independently with supervision ByteTrack, and stores typed frame-level detections in SQLite.

1. Vehicle stream: native UVH-26 DAMO-YOLO-L checkpoint (.pth), DAMO-YOLO Infer class, 640 × 640 input, confidence 0.25, class-agnostic torchvision NMS IoU 0.85.
2. Person/signal stream: YOLO26x COCO, classes Person (0) and Traffic Light (9), image size 960, person confidence 0.30, traffic-light confidence 0.25.
3. Tracking: separate ByteTrack instances, activation threshold 0.25, lost buffer 45, frame rate 30. Trackers reset for each uploaded video job. Traffic lights are not tracked.

The DAMO checkpoint is loaded natively. This backend does not require an ONNX/TensorRT export. The generated UVH-26 config and the .pth compatibility patch reproduce the validated notebook setup.

## Endpoints

- GET /health — service health
- GET /api/v1/models — configured detector/tracker settings
- POST /api/v1/videos — upload and process a video
- GET /api/v1/jobs/{job_id} — inference job status
- GET /api/v1/jobs/{job_id}/detections — paginated detections
- WS /ws/jobs/{job_id} — job progress updates
- POST /api/v1/reid/candidates — rank cross-camera vehicle/person track candidates
- POST /api/v1/reid/links — operator-confirm a cross-camera identity link and assign a global ID
- GET /api/v1/reid/identities — list confirmed global identities

## Setup (from repository root)

Use Python 3.10–3.12. Install a PyTorch/torchvision build that matches your CUDA runtime before the other dependencies.

    python scripts/prepare_damo_yolo.py --repo-dir third_party/DAMO-YOLO
    pip install -r backend/requirements.txt
    pip install -r third_party/DAMO-YOLO/requirements.txt

Place the official UVH-26 checkpoint at backend/models/UVH-26-MV-DAMO-YOLO-L.pth. Copy backend/.env.example to backend/.env. Set VISIONNEX_VEHICLE_WEIGHTS, VISIONNEX_DAMO_REPO and VISIONNEX_DAMO_CONFIG if your paths differ. YOLO26x weights may download on first inference; keep all weights outside Git.

Start the API:

    uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000

Open http://localhost:8000/docs. Upload an authorized video through POST /api/v1/videos, poll the returned job ID, and retrieve detections through the paginated endpoint.

## Explicit limitations

The detector does not implement camera registration/geo-tagging, crowd analytics, cross-camera Re-ID, ANPR/OCR, traffic-flow/congestion analytics, event intelligence, traffic-signal state classification, intelligent search, evidence clip retrieval, PostgreSQL/PostGIS, authentication or an evidence chain-of-custody. ByteTrack IDs are local to one video job and are not global physical identities. Detection-record counts are not unique vehicle counts.

SQLite and FastAPI BackgroundTasks are prototype choices only. See backend/SYNOPSIS_ALIGNMENT.md for the full staged roadmap and acceptance criteria.

## Safety and data governance

Process only video you are authorized to use. Define access controls, retention/deletion rules and audit logging before real-world deployment. This research prototype is not a certified surveillance or evidentiary system.
