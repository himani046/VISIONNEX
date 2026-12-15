# VISIONNEX Model Training

Hybrid data strategy: Indian datasets are the primary domain; international datasets are used for complementary identity benchmarks and controlled comparisons.

## Dataset roles

| Dataset | Intended use | Important limitation |
|---|---|---|
| UVH-26 (IISc) | Primary Indian CCTV vehicle detection and fine-grained vehicle classes | Image dataset; not a synchronized multi-camera Re-ID video benchmark |
| IDD (IIIT Hyderabad) | Indian road-scene diversity and detection/segmentation domain adaptation | Check the selected release's annotation format and license before conversion |
| DATS_2022 | Supplementary Indian traffic detection | Verify class taxonomy, split and annotation quality before mixing |
| VeRi-776 | Vehicle Re-ID training and benchmark comparison | Not Indian traffic; identity benchmark, not detector training |
| CityFlowV2 | Multi-camera tracking/Re-ID evaluation and research comparison | Not Indian traffic; access governed by dataset terms |

Do not combine datasets blindly. Keep source dataset, original IDs, camera IDs, sequence IDs and split provenance in the metadata. Never merge identity labels from different datasets into one identity namespace.

## Suggested Drive layout

```text
MyDrive/VISIONNEX-Research/
  datasets/
    raw/       # original downloads; do not modify
    processed/ # generated crops and converted annotations
    manifests/ # checksums, license notes, split manifests
  runs/
    detector/
    reid/
  exports/
    detector/
    reid/
```

Keep raw data outside Git. Do not upload datasets, videos, crops, or model weights to this repository.

## First training experiment: Indian vehicle detector

1. Download UVH-26 from its official dataset page and read its license/usage terms.
2. Preserve the original release unchanged in `datasets/raw/UVH-26/`.
3. Inspect the actual annotation files and class list. Do not assume the dataset is already YOLO-formatted.
4. Convert using a dataset-specific adapter only after the annotation schema is verified.
5. Create a fixed train/validation/test split. Avoid random frame-level splitting when images are related to the same camera/time sequence.
6. Generate a Ultralytics dataset YAML with the actual class names and processed paths.
7. Run `python training/scripts/audit_yolo_dataset.py --data /path/to/data.yaml`.
8. Train using `python training/scripts/train_detector.py --data /path/to/data.yaml`.
9. Evaluate on a held-out Indian test split and record mAP50, mAP50-95, precision and recall.

Initial T4 experiment defaults are conservative starting points, not claimed optimal settings: 640 image size, 30 epochs, batch 8, 2 workers, seed 42. Reduce batch or use a smaller image size if CUDA memory is insufficient.

## Re-ID experiment

Train an OSNet-family model on VeRi-776 using its official identity/camera split. Evaluate Rank-1 and mAP on the official benchmark protocol. Then evaluate domain transfer on an Indian multi-camera dataset only if it supplies reliable vehicle identity and camera labels. UVH-26 alone cannot validate cross-camera identity matching.

## Reproducibility

For every experiment, save:
- dataset version, source URL, license and checksum manifest;
- exact split manifest and class mapping;
- Python, PyTorch, CUDA, Ultralytics versions;
- model initialization/checkpoint and all hyperparameters;
- random seed, training logs, validation metrics and test metrics;
- hardware/runtime details.

Do not report test-set results used for model selection. Do not claim Indian cross-camera Re-ID performance without an Indian identity-labelled test set.
