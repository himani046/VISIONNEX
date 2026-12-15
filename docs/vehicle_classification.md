# VISIONNEX Track Labels and Vehicle Categories

## Track-level stabilization

Use scripts/stabilize_tracks.py to preserve frame-level predictions and calculate one majority class for each local track. The grouping key includes object_type and track_id, and camera_id/job_id when those columns are present. Confidence sum breaks ties after observation count.

Example for the notebook's one-video tracking CSV:

    python scripts/stabilize_tracks.py --input tracked_detections.csv --output verified_tracks.csv --verified-track vehicle:113:Three-wheeler

The explicit override records the notebook's visual verification of vehicle Track 113 as Three-wheeler. It does not alter Person Track 113. Manual corrections are opt-in and are never silently applied to unrelated videos.

Output columns:
- original_class: original frame-level detector label.
- stable_class: majority track label, or explicit manual correction.
- class_consistency: fraction of observations agreeing with the majority class.
- verification_status: automatic_majority or manually_verified.

## Operational vehicle categories

UVH-26 labels are consolidated into eight operational categories:

| Operational category | Original UVH-26 labels |
|---|---|
| Car | Hatchback, Sedan, SUV, MUV |
| Three-wheeler | Three-wheeler |
| Two-wheeler | Two-wheeler |
| Bus | Bus, Mini-bus, Tempo-traveller |
| Truck | Truck |
| LCV / Van | LCV, Van |
| Bicycle | Bicycle |
| Other | Others |

Person and traffic-light records retain their own categories. Original class labels and stable labels are preserved; mapping is post-processing and does not retrain or modify UVH-26.

Run category mapping and write a summary CSV:

    python scripts/vehicle_category_mapping.py --input verified_tracks.csv --output vehicle_categories.csv --summary-output category_summary.csv

The summary counts detection records, not unique physical vehicles. Track IDs are local to a video/job and are not cross-camera identities.
