# VISIONNEX

A research prototype for multi-camera vehicle tracking, traffic intelligence, event intelligence and video evidence retrieval.

## Repository layout

- src/ — React + Vite command interface.
- backend/ — FastAPI service and hybrid video-inference pipeline.
- scripts/ — reproducible setup and data-processing utilities.
- docs/ — architecture, class mapping and implementation notes.

## Backend — hybrid video inference

The validated Colab architecture is preserved in the backend:

- UVH-26 DAMO-YOLO-L uses the original native UVH-26 .pth checkpoint through DAMO-YOLO's Infer class.
- YOLO26x detects COCO Person (class 0) and Traffic Light (class 9).
- Vehicle confidence 0.25; person confidence 0.30; traffic-light confidence 0.25.
- Vehicle duplicate suppression uses class-agnostic torchvision NMS at IoU 0.85.
- Independent supervision ByteTrack instances track vehicles and people; traffic lights are not tracked.
- The default API processes every frame (frame stride 1).

No ONNX/TensorRT conversion is required by this implementation. See docs/hybrid_detection_architecture.md for exact checkpoint/config setup and the recorded Colab experiment.

### Prepare DAMO-YOLO

From the repository root:

    python scripts/prepare_damo_yolo.py --repo-dir third_party/DAMO-YOLO

Install a PyTorch and torchvision build appropriate for your hardware, then install:

    pip install -r backend/requirements.txt
    pip install -r third_party/DAMO-YOLO/requirements.txt

Place the official UVH-26 checkpoint at backend/models/UVH-26-MV-DAMO-YOLO-L.pth. Copy backend/.env.example to backend/.env and adjust paths if needed. YOLO26x weights may download on first inference.

Start the API:

    uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000

Open http://localhost:8000/docs. Upload authorized video using POST /api/v1/videos, poll GET /api/v1/jobs/{job_id}, and retrieve results from GET /api/v1/jobs/{job_id}/detections.

## Frontend

    npm install
    npm run dev

## Implementation status

**Implemented prototype:** video-file upload, OpenCV decoding, typed SQLite detection persistence, job status/progress, REST endpoints and WebSocket progress updates. The hybrid UVH-26 DAMO + YOLO26x detector, vehicle NMS and independent ByteTrack pipeline were validated in Colab; their native-checkpoint backend integration is now committed, with runtime validation on the API still pending. Offline analysis includes track-level class stabilization, the manually verified correction for vehicle Track 113, and operational vehicle-category mapping.

**Not implemented yet:** RTSP camera ingestion, camera registration/geo-tagging, crowd density analytics, cross-camera Re-ID, ANPR/OCR, traffic-event rules, traffic-signal state recognition, vector search, evidence clip retrieval, authentication, audit trail and evidence chain-of-custody. Track IDs are local to one video job and must not be interpreted as cross-camera identities.

All outputs are research/demo results. Use only footage and datasets you are authorized to process; this prototype is not a certified surveillance or evidentiary system.
