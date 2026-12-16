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

**As of 16 December 2026:** AI detection and tracking foundation implemented; downstream intelligence modules are partially implemented or pending. This is a research prototype, not a production-ready system.

| Synopsis module | Status | Current implementation / remaining work |
|---|---|---|
| Camera registration and geo-tagging | Prototype implemented | Camera IDs, coordinates, status, Leaflet map and video association; live connectivity remains. |
| Video collection and processing | Prototype implemented | Recorded uploads, OpenCV, local inference, Kaggle GPU batches, SQLite and job progress; RTSP and full runtime validation remain. |
| Traffic intelligence | Partial | Vehicle detection, local ByteTrack and summary statistics; flow, occupancy and congestion remain. |
| Smart crowd intelligence | Partial | Person detection and threshold-based event candidates; location-aware thresholds and density heatmaps remain. |
| Cross-camera intelligence | Pending | Controlled research evaluation with staged or synthetic footage and known ground truth remains. |
| Real-time event intelligence | Partial | Heuristic event candidates and review status; automatic alerts and validation remain. |
| Intelligent video search | Partial | Job, object, class, local track, confidence and timestamp filters; expanded retrieval remains. |
| Evidence retrieval | Partial | Annotated MP4 generation, H.264 playback and download; relevant clip extraction and integrity auditing remain. |
| Central dashboard | Prototype implemented | React interface, camera map, uploads, observations and video playback. |
| Security and deployment | Pending | Authentication, authorization, audit logs, retention controls and PostgreSQL/PostGIS migration. |

### Completed technical foundation

- Native UVH-26 DAMO-YOLO-L (14 vehicle classes), YOLO26x person and traffic-light detection, vehicle NMS and independent ByteTrack streams.
- Track-level class stabilization and eight operational vehicle categories.
- Local and optional Kaggle GPU processing, REST APIs, backend WebSocket progress and SQLite persistence.
- Annotated-video rendering and browser-compatible H.264 encoding.

### Validation status

The documented Colab experiment processed 2,936 frames (97.87 seconds), with 7.47 average detection FPS and 64,251 tracked detection records. These are single-clip results, not accuracy metrics or verified unique-object counts. Full API runtime validation, labelled evaluation and integration testing remain necessary.

### Optional Indian number plate recognition

VISIONNEX can optionally run [subash9940/indian-number-plate-recognition](https://github.com/subash9940/indian-number-plate-recognition) on any **completed** video job while leaving the hybrid detector and Kaggle pipeline unchanged. Install the external repository, optional dependencies and pretrained weights according to [docs/indian_anpr.md](docs/indian_anpr.md). Choose a completed job in **Observed objects** and press **RUN INDIAN ANPR**, then use the exact plate search to view potential matches across registered cameras. These are unverified OCR matches, not confirmed cross-camera identities or timed journeys. No upstream code or model weights are committed to VISIONNEX.

### Next milestones

- [ ] Controlled cross-camera research demonstration using staged or synthetic authorized footage and known ground truth.
- [x] Optional Indian plate OCR adapter and candidate cross-camera plate search (requires external model installation; model not yet end-to-end validated).
- [ ] Location-aware aggregate crowd analysis, heatmaps and configurable thresholds.
- [ ] Traffic flow and congestion analytics.
- [ ] Automatic event alerts and human review.
- [ ] Expanded structured search and evidence clip retrieval.
- [ ] Authentication, access controls, database migration and end-to-end evaluation.

Indian ANPR/OCR integration endpoints and browser controls are available as an **optional, manually started** feature; runtime model validation is pending. Traffic-light state recognition and vector search are pending. Setup and licensing: [Indian ANPR module](docs/indian_anpr.md). Track IDs are local to a video job and object type, not global identities. Use only authorized footage. See [hybrid detection architecture](docs/hybrid_detection_architecture.md) and [demo API documentation](docs/demo_api.md).


## Optional Kaggle GPU batch processing

VISIONNEX now includes an isolated Kaggle batch worker under `kaggle_worker/`. The existing `POST /api/v1/videos` endpoint remains the local-inference path. The frontend's **Use Kaggle GPU** checkbox switches to `POST /api/v1/kaggle/batches`, accepts multiple videos, and displays batch/chunk completion progress. Results are imported into the same SQLite `jobs` and `detections` tables, so the existing observations screen can inspect a completed video job.

Before enabling it:

1. Install and authenticate Kaggle CLI on the machine running FastAPI (not in the browser): `pip install kaggle`, then configure the CLI using Kaggle's official account settings. Keep credentials outside Git.
2. Copy `backend/.env.example` to `backend/.env` and set `VISIONNEX_KAGGLE_USERNAME`, `VISIONNEX_KAGGLE_KERNEL_SLUG` (for example `username/visionnex-batch-worker`) and `VISIONNEX_KAGGLE_DATASET_SLUG` (for example `username/visionnex-batch-input`). The dataset and kernel slugs must belong to that username.
3. Ensure the two model files are present at the configured paths. The controller stages copies into the private Kaggle input dataset for each chunk; these large files are uploaded with each dataset version.
4. Confirm GPU notebook access and quota in Kaggle. Default chunk size is 10 videos; adjust `VISIONNEX_KAGGLE_BATCH_SIZE` to suit video lengths and available session time.
5. Restart the API and test with one short authorized video before submitting a large batch.

The API processes chunks sequentially. Batch-level progress is updated between chunks; Kaggle's script writes per-video progress records, which are imported when a chunk finishes. The browser cannot receive live frame-level progress from inside a running Kaggle kernel in this version. Kaggle free GPU availability, quota and session duration are controlled by Kaggle and cannot be guaranteed. This is a batch GPU workflow, not continuous RTSP processing. See `kaggle_worker/README.md` for details.
