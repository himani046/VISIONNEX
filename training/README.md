**Dataset register:** See [DATASET_INVENTORY.md](DATASET_INVENTORY.md) for the source-checked module-wise inventory, acquisition priorities, limitations, license checks and acceptance gates. Do not download or train on a candidate dataset until its actual files and terms pass the checks there.

# VISIONNEX Model Training — Synopsis-Aligned Plan

Training is one part of VISIONNEX, not the whole project. The approved synopsis requires traffic intelligence, crowd intelligence, cross-camera association, event alerts, intelligent video search and evidence retrieval. Each model must be tied to a module and evaluated on a suitable held-out dataset.

## Module-to-model/data map

| Synopsis module | Model/algorithm work | Dataset strategy | Required evaluation |
|---|---|---|---|
| Video processing | OpenCV/FFmpeg decode, timestamps and frame sampling | Authorized recorded camera clips | Decode success, timestamp correctness, throughput |
| Traffic intelligence | YOLO vehicle detector + ByteTrack; line/region analytics | UVH-26 primary Indian CCTV detection; IDD and DATS_2022 supplementary after annotation audit | Precision, recall, mAP50, mAP50–95; count error; IDF1/HOTA for tracks |
| Crowd intelligence | Person detection + person tracking; ROI-based density and movement summaries | IDD/other appropriately licensed person-labelled data plus authorized local clips | Person detection metrics, count/density error, event precision/recall |
| Cross-camera intelligence | Vehicle Re-ID embeddings + time/geographic candidate filtering; optional ANPR agreement | VeRi-776 and CityFlowV2 for benchmark development; Indian identity-labelled camera sequences required for Indian-domain validation | Rank-1/Rank-k, mAP, false association rate, IDF1/HOTA where applicable |
| ANPR | Indian plate detector + OCR | Dedicated Indian number-plate dataset with suitable plate/character labels and usage rights | Plate detection rate, exact character accuracy, normalized edit distance |
| Event intelligence | Initially transparent rules over tracks, flow, density and configured regions; learned event models only with labelled event data | Event-labelled authorized clips for each event type | Event precision, recall, F1, false alerts per camera-hour |
| Intelligent search | Structured metadata filters; visual embeddings + FAISS/pgvector only after validation | Query/relevance-labelled retrieval set | Precision@K, Recall@K, retrieval latency |
| Evidence retrieval | Clip extraction and metadata/integrity pipeline; not a standalone detector | Authorized source clips and event annotations | Correct clip/time/camera, integrity verification, retrieval latency |

## Dataset roles and limits

- **UVH-26 (IISc):** primary Indian CCTV vehicle detection data. It is not a synchronized multi-camera identity benchmark.
- **IDD:** Indian road-scene diversity. Inspect the chosen release, class taxonomy, annotation format and license before conversion.
- **DATS_2022:** supplementary Indian traffic data. Audit class mapping, annotation quality and split provenance before mixing.
- **VeRi-776:** vehicle Re-ID training/benchmark data; non-Indian domain, so it cannot alone establish Indian deployment performance.
- **CityFlowV2:** multi-camera vehicle tracking/Re-ID benchmark; useful for methodology and comparison, but not Indian traffic.
- **Indian multi-camera identity data:** required before making a claim about Indian cross-camera association. If unavailable, report cross-camera evaluation as a limitation and collect an authorized, consent/governance-reviewed evaluation set.
- **Indian ANPR data:** must be sourced separately. Do not assume UVH-26, IDD or DATS_2022 provides the plate annotations needed for OCR.

Do not combine datasets blindly. Preserve source dataset, original IDs, camera IDs, sequence IDs and split provenance. Never merge identity labels from different datasets into one identity namespace. Split by camera/sequence where possible to reduce leakage.

## Suggested Drive layout

```text
MyDrive/VISIONNEX-Research/
  datasets/raw/
  datasets/processed/
  datasets/manifests/
  runs/detector/
  runs/crowd/
  runs/reid/
  runs/anpr/
  runs/events/
  exports/
```

Keep raw data, videos, crops and weights outside Git. Store scripts, configs, manifests without private data, and experiment reports in Git.

## First training experiment: Indian vehicle detector

1. Download UVH-26 from its official source and review the license.
2. Preserve the original release unchanged.
3. Inspect actual annotation schema and exact class list.
4. Convert with a dataset-specific adapter only after schema verification.
5. Create fixed train/validation/test splits; avoid related camera/time leakage.
6. Create a YAML using the exact verified class mapping.
7. Run `python training/scripts/audit_yolo_dataset.py --data /path/to/data.yaml`.
8. Train with `python training/scripts/train_detector.py --data /path/to/data.yaml`.
9. Evaluate against a held-out Indian test set and a pretrained baseline.

Initial T4 defaults (640 image size, 30 epochs, batch 8, 2 workers, seed 42) are starting points, not optimized settings. Adjust batch size to actual GPU memory.

## Subsequent experiments

1. Person/vehicle detector evaluation and crowd counting.
2. Vehicle Re-ID on official VeRi-776 protocol; benchmark on CityFlowV2.
3. Indian-domain cross-camera evaluation only when reliable Indian identity labels are available.
4. Indian plate detection and OCR as a separate dataset/model pipeline.
5. Event rules first; train event classifiers only when event-labelled video is available.
6. Retrieval evaluation using labelled queries and relevant clips.

## Reproducibility checklist

For each run save dataset version/source/license/checksums, split manifests, class mapping, software/CUDA versions, initial checkpoint, hyperparameters, seed, logs, metrics, hardware and model artifact. Never tune against the test set or report proposed targets as results.
