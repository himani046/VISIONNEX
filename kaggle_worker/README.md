# VISIONNEX Kaggle GPU batch worker

This worker runs the existing VISIONNEX detector on batches of uploaded videos using a Kaggle GPU notebook. It is intentionally isolated from the local FastAPI inference path.

## Requirements

- Kaggle account with notebook GPU access enabled.
- Kaggle CLI installed and authenticated on the machine running the VISIONNEX API/controller.
- The two model files available locally:
  - `backend/models/UVH-26-MV-DAMO-YOLO-L.pth`
  - `yolo26x.pt`
- Python dependencies in `backend/requirements.txt` and the vendored DAMO-YOLO requirements.

Set these environment variables on the API host (never commit Kaggle credentials):

- `VISIONNEX_KAGGLE_USERNAME`: Kaggle account username.
- `VISIONNEX_KAGGLE_KERNEL_SLUG`: unique kernel slug, e.g. `your-user/visionnex-batch-worker`.
- `VISIONNEX_KAGGLE_DATASET_SLUG`: unique dataset slug, e.g. `your-user/visionnex-batch-input`.
- `VISIONNEX_KAGGLE_WORKDIR`: writable local staging directory (default `./data/kaggle`).
- `VISIONNEX_KAGGLE_BATCH_SIZE`: videos per Kaggle run (default 10).
- `VISIONNEX_KAGGLE_ACCELERATOR`: Kaggle accelerator name (default `NvidiaTeslaT4`).

Kaggle CLI authentication should use its standard local credential configuration. Do not put `kaggle.json` in this repository or expose its token to the browser.

## Workflow

The controller stages one bounded chunk as a Kaggle dataset, updates the worker kernel metadata to attach that dataset and request a GPU, pushes the kernel, polls its state, and downloads the output archive. A batch with hundreds of videos is split into sequential chunks to respect free-session limits. The browser can poll VISIONNEX batch status; it does not connect directly to Kaggle.

The kernel writes `results/detections.jsonl`, `results/video_status.jsonl`, and `results/batch_status.json`. Each video gets fresh ByteTrack trackers; track IDs are never shared across videos.

## Important limitations

Kaggle sessions and free GPU quotas are temporary and quota-limited. This is batch execution, not a permanent GPU server or live RTSP pipeline. The API host must have enough disk space to stage uploads, weights and outputs. Dataset upload and kernel startup can take time. For hundreds of videos, use conservative chunk sizes and monitor the Kaggle account's quota.

The worker uses the same detector settings as the VISIONNEX API: UVH-26 native DAMO-YOLO-L (.pth), YOLO26x person/traffic-light detections, confidence thresholds, vehicle NMS and independent ByteTrack streams. It does not replace or alter the local inference implementation.

## Local CLI smoke checks

```bash
kaggle --version
kaggle kernels list --mine
kaggle datasets list --mine
```

The first real GPU run should be treated as an integration test: Kaggle account permissions, accelerator availability, dataset visibility, internet access and model compatibility depend on account/runtime state.
