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

### Model weights — download before local inference

The model checkpoints are intentionally **not stored in this Git repository**. The DAMO-YOLO inference source and VISIONNEX UVH-26 configuration are included under `third_party/DAMO-YOLO/` (upstream Apache-2.0 license and NOTICE retained). Download the exact weights used by the hybrid pipeline from their official model repositories:

| Model | Purpose | Download | Destination |
|---|---|---|---|
| UVH-26 DAMO-YOLO-L | 14 Indian vehicle classes | [Download .pth (348 MB)](https://huggingface.co/iisc-aim/UVH-26/resolve/main/weights/DAMO-YOLO-L/UVH-26-MV-DAMO-YOLO-L.pth) | `backend/models/UVH-26-MV-DAMO-YOLO-L.pth` |
| YOLO26x | Person and traffic-light detection | [Download .pt (119 MB)](https://huggingface.co/Ultralytics/YOLO26/resolve/main/yolo26x.pt) | Project root: `yolo26x.pt` |

Sources: [AIM@IISc UVH-26 model card](https://huggingface.co/iisc-aim/UVH-26) · [Ultralytics YOLO26 weights](https://huggingface.co/Ultralytics/YOLO26).

Create the vehicle-model directory before saving the checkpoint:

    mkdir -p backend/models

On Windows PowerShell:

    New-Item -ItemType Directory -Force backend\models

Keep both downloaded weight files out of Git. The repository's `.gitignore` excludes model artifacts; do not force-add them. If YOLO26x is not placed in the project root, Ultralytics may download it automatically on first model initialization when network access is available.

### DAMO-YOLO source and UVH-26 configuration

The upstream DAMO-YOLO source is vendored directly in `third_party/DAMO-YOLO/`; it is not a submodule and does not need a separate clone. The UVH-26 14-class configuration is tracked at `third_party/DAMO-YOLO/configs/uvh26_damoyolo_L.py`.

From the repository root, run the preparation script to apply the native `.pth` compatibility patch and refresh the UVH-26 class file:

    python scripts/prepare_damo_yolo.py --repo-dir third_party/DAMO-YOLO

Install a PyTorch and torchvision build appropriate for your hardware, then install:

    pip install -r backend/requirements.txt
    pip install -r third_party/DAMO-YOLO/requirements.txt

Copy backend/.env.example to backend/.env and confirm the model paths point to the downloaded files. The expected vehicle checkpoint path is backend/models/UVH-26-MV-DAMO-YOLO-L.pth.

Start the API from the repository root:

    uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000

Open http://localhost:8000/docs. Upload authorized video using POST /api/v1/videos, poll GET /api/v1/jobs/{job_id}, and retrieve results from GET /api/v1/jobs/{job_id}/detections.

## Frontend

    npm install
    npm run dev

## Implementation status

**Implemented prototype:** video-file upload, OpenCV decoding, typed SQLite detection persistence, job status/progress, REST endpoints and WebSocket progress updates. The hybrid UVH-26 DAMO + YOLO26x detector, vehicle NMS and independent ByteTrack pipeline were validated in Colab; their native-checkpoint backend integration is now committed, with runtime validation on the API still pending. Offline analysis includes track-level class stabilization, the manually verified correction for vehicle Track 113, and operational vehicle-category mapping.

**Not implemented yet:** RTSP camera ingestion, camera registration/geo-tagging, crowd density analytics, cross-camera Re-ID, ANPR/OCR, traffic-event rules, traffic-signal state recognition, vector search, evidence clip retrieval, authentication, audit trail and evidence chain-of-custody. Track IDs are local to one video job and must not be interpreted as cross-camera identities.

All outputs are research/demo results. Use only footage and datasets you are authorized to process; this prototype is not a certified surveillance or evidentiary system.


## Optional Kaggle GPU batch processing

VISIONNEX now includes an isolated Kaggle batch worker under `kaggle_worker/`. The existing `POST /api/v1/videos` endpoint remains the local-inference path. The frontend's **Use Kaggle GPU** checkbox switches to `POST /api/v1/kaggle/batches`, accepts multiple videos, and displays batch/chunk completion progress. Results are imported into the same SQLite `jobs` and `detections` tables, so the existing observations screen can inspect a completed video job.

Before enabling it:

1. Install and authenticate Kaggle CLI on the machine running FastAPI (not in the browser): `pip install kaggle`, then configure the CLI using Kaggle's official account settings. Keep credentials outside Git.
2. Copy `backend/.env.example` to `backend/.env` and set `VISIONNEX_KAGGLE_USERNAME`, `VISIONNEX_KAGGLE_KERNEL_SLUG` (for example `username/visionnex-batch-worker`) and `VISIONNEX_KAGGLE_DATASET_SLUG` (for example `username/visionnex-batch-input`). The dataset and kernel slugs must belong to that username.
3. Ensure the two model files are present at the configured paths. The controller stages copies into the private Kaggle input dataset for each chunk; these large files are uploaded with each dataset version.
4. Confirm GPU notebook access and quota in Kaggle. Default chunk size is 10 videos; adjust `VISIONNEX_KAGGLE_BATCH_SIZE` to suit video lengths and available session time.
5. Restart the API and test with one short authorized video before submitting a large batch.

The API processes chunks sequentially. Batch-level progress is updated between chunks; Kaggle's script writes per-video progress records, which are imported when a chunk finishes. The browser cannot receive live frame-level progress from inside a running Kaggle kernel in this version. Kaggle free GPU availability, quota and session duration are controlled by Kaggle and cannot be guaranteed. This is a batch GPU workflow, not continuous RTSP processing. See `kaggle_worker/README.md` for details.
