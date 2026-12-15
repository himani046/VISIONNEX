# VISIONNEX Vehicle Classification

## Operational categories

UVH-26 vehicle labels are consolidated into eight operational categories:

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

The original `class_name` and `stable_class` fields are retained. The additional
`vehicle_category` field is used for operational analytics. Person and traffic-light
records retain their respective labels.

## Run

```bash
python scripts/vehicle_category_mapping.py \
  --input input_tracking.csv \
  --output categorized_tracking.csv
```

## Tracking and verification notes

- Frame-level detector predictions are preserved in `original_class`.
- `stable_class` contains the track-level class estimate.
- `vehicle_category` contains the consolidated operational category.
- `verification_status` distinguishes automatic majority labels from manually
  verified corrections when that field is present.
- Local tracker IDs are not global physical-object identities.
- Detection-record counts must not be reported as unique vehicle counts.

This is a post-processing mapping. It does not retrain the detector or change
the original UVH-26 model classes.
