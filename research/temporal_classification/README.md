# VISIONNEX ARATC research experiment

This folder is isolated on branch `research/aratc-temporal-classification`.
It does not change the production detector, ByteTrack, SQLite schema, or `main`.

## Actual VISIONNEX input contract

The backend persists these columns in SQLite `detections`:
`job_id, frame, timestamp_sec, track_id, class_id, object_type, class_name, confidence, x1, y1, x2, y2`.

Export rows for one or more completed jobs to CSV. The experiment groups tracks by
`job_id + object_type + track_id`; local ByteTrack IDs must never be merged across jobs.

Example SQLite export:

```sql
SELECT job_id, frame, timestamp_sec, track_id, class_id, object_type,
       class_name, confidence, x1, y1, x2, y2
FROM detections
WHERE track_id IS NOT NULL
ORDER BY job_id, object_type, track_id, frame;
```

## Methods compared

- Frame-wise: raw detector `class_name`.
- Majority: most frequent class per track; confidence sum breaks ties.
- ARATC: confidence-weighted class accumulation, where each observation's weight
  is detector confidence raised to gamma, multiplied by its local temporal
  agreement raised to beta.

For observation i with class c_i, confidence q_i, and local agreement a_i:

`w_i = q_i^gamma * a_i^beta`

`S(c) = sum_i w_i * I(c_i = c)`

The local agreement is the fraction of same-class observations in a symmetric
frame-order neighborhood of radius r. This is a proposed reliability proxy,
not a calibrated probability of correctness. Parameter sensitivity must be
reported; choose parameters on validation data, not test data.

## Run

```bash
pip install pandas numpy
python -m research.temporal_classification.aratc --input detections.csv --output results
```

Run a parameter sweep on validation data for gamma, beta and radius before
freezing settings for a held-out test set.

## Important scientific constraints

- This is an offline track-label aggregation experiment, not a trained neural network.
- The method's novelty is not established. Compare against trajectory voting,
  confidence-weighted voting and temporal label smoothing in the literature.
- Track stability is not classification accuracy. Without independent labels,
  report transition rate and runtime only.
- Do not use the manually corrected Track 113 label from the demo clip in generic
  evaluation. Exclude manually corrected tracks or report them separately.
- Existing VISIONNEX recorded clip counts/FPS are system context only; they do not
  measure ARATC performance.
