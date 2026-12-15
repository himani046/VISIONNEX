# VISIONNEX Backend — Synopsis-Aligned Implementation

VISIONNEX is a unified AI framework for **cross-camera tracking, event intelligence and evidence retrieval**. This backend is being built in staged, testable milestones against the approved project synopsis. It is not intended to stop at single-video vehicle detection.

## Synopsis-to-implementation contract

The authoritative project scope is:

1. Camera registration and geo-tagging.
2. Authorized video collection and processing.
3. Traffic intelligence.
4. Smart crowd intelligence.
5. Cross-camera intelligence using appearance, timestamps and camera locations.
6. Real-time event alerts.
7. Intelligent video search.
8. Evidence retrieval with timestamp, camera location and detected-object details.

The five stated objectives are the acceptance criteria: centralized geo-tagged cameras; real-time traffic and crowd analysis; cross-camera association; camera/time/object search; and alerts plus incident evidence on a centralized police dashboard.

## Current implementation status

| Capability | Status | What exists / what remains |
|---|---|---|
| Video ingestion | Prototype | Upload of authorized recorded video |
| Detection | Prototype | YOLO inference; current default model is general-purpose |
| Within-camera tracking | Prototype | ByteTrack IDs local to a processing job |
| Camera registry + geo-tagging | Not implemented | Camera IDs, coordinates, metadata and camera-to-video association |
| Traffic intelligence | Partial | Detection/tracks exist; flow, occupancy and congestion analytics remain |
| Crowd intelligence | Not implemented | Person counting, density, movement and calibrated anomaly rules |
| Cross-camera Re-ID | Not implemented | Appearance embeddings plus temporal/geospatial candidate association |
| ANPR | Not implemented | Indian plate detection, OCR and confidence handling |
| Event intelligence | Not implemented | Event rules, severity, alert lifecycle and linked evidence |
| Intelligent search | Not implemented | Filters by camera, time, object, vehicle and event; optional visual similarity |
| Evidence retrieval | Not implemented | Clip extraction, metadata, access audit and integrity manifest |
| Central dashboard integration | Partial | REST/WebSocket job progress only; synopsis workflows are not complete |

Do not describe a capability as implemented until its code, API, tests and end-to-end workflow exist. Do not represent a local ByteTrack ID as a cross-camera identity. Re-ID outputs must be treated as candidate associations with confidence, not definitive identity claims.

## Required architecture

```text
Camera Registry + Geo-tagging
            |
Authorized Video Ingestion (camera_id, timestamp, source)
            |
OpenCV / FFmpeg Processing
            |
YOLO Detection + ByteTrack (camera-local tracks)
            |
   +--------+----------+----------------+
   |                   |                |
Traffic analytics  Crowd analytics  Cross-camera association
   |                   |             Re-ID + time + geography
   +-------------------+----------------+
                       |
                Event Intelligence
                       |
        Search Index + Evidence Retrieval
                       |
          Centralized Police Dashboard
```

ANPR/OCR is an additional vehicle intelligence signal and searchable attribute. It must not be treated as a replacement for appearance/time/location association. PostgreSQL/PostGIS is the intended spatial production data layer; FAISS or pgvector can support visual similarity search. SQLite is only a local prototype store.

## Implementation order and acceptance gates

### Milestone 1 — Ingestion and camera foundation
- Camera registry: stable camera ID, display name, latitude/longitude, location description, metadata and status.
- Every video job must reference a registered camera or explicitly be marked as an unregistered test source.
- Persist source timestamp, frame timestamp and camera ID with every observation.
- Validate upload size, file type and decodability; retain authorized-source provenance.
- Acceptance: create/list/update camera; upload a clip against a camera; retrieve observations with camera and timestamps.

### Milestone 2 — Detection, tracking and traffic/crowd analytics
- Configure relevant person and vehicle classes; document class mapping per detector.
- Keep ByteTrack IDs camera/job-local.
- Traffic: virtual counting lines/regions, counts, flow, occupancy and congestion thresholds.
- Crowd: person counts, density estimates and movement summaries; camera calibration/ROI required for meaningful density.
- Acceptance: repeatable per-camera metrics on held-out clips with documented precision/recall and event false-positive rates.

### Milestone 3 — Cross-camera association
- Train/evaluate a vehicle Re-ID embedding model; add person Re-ID only if supported by scope/data and privacy review.
- Candidate matching must use appearance similarity, elapsed time, camera topology/geographic plausibility and optional ANPR agreement.
- Persist candidate score, evidence factors, model version and decision state (accepted/rejected/review).
- Acceptance: evaluate on identity-labelled multi-camera sequences using Rank-1/mAP, IDF1/HOTA where applicable, false association rate and ablations. Never claim Indian-domain performance without an Indian identity-labelled test set.

### Milestone 4 — Event intelligence and alerts
- Start with explainable, configurable rules over detections/trajectories: congestion, configured traffic events, crowd-density threshold and selected incident cues.
- Do not claim accident or suspicious-activity recognition from a generic detector. Such classes need event-labelled data and separate validation.
- Alerts must carry event type, severity, camera, location, timestamps, related tracks and evidence references.
- Acceptance: event-level precision, recall, F1 and false alerts per camera-hour on a held-out evaluation set.

### Milestone 5 — Intelligent search and evidence retrieval
- Structured search by camera, time range, object class, track/candidate identity, vehicle/plate and event.
- Optional vector similarity search using FAISS/pgvector after embedding quality is validated.
- Extract relevant clips with pre/post-event context, timestamps, camera metadata and integrity hashes.
- Add role-based authorization and audit logs before presenting evidence as investigation material.
- Acceptance: Precision@K, Recall@K, retrieval latency, clip correctness and integrity verification.

### Milestone 6 — Dashboard integration and deployment
- Integrate camera map, camera detail, analytics, cross-camera movement history, alerts, search and evidence review.
- Replace local SQLite with PostgreSQL/PostGIS for multi-camera deployment.
- Move long-running inference to a worker/queue architecture; BackgroundTasks is prototype-only.
- Add authentication, authorization, retention controls, observability and deployment tests.

## Dataset policy

Use Indian data for primary domain adaptation and Indian held-out evaluation. Use international identity benchmarks only for complementary training/comparison. Dataset choice and its limitation must be documented in `training/README.md`. Do not mix identity IDs across datasets or leak cameras/sequences across train and test splits.

## Evaluation policy

Metrics are module-specific; a detector mAP score does not validate the full VISIONNEX system.

- Detection: precision, recall, mAP50, mAP50–95, inference latency.
- Tracking: IDF1, HOTA, MOTA, ID switches.
- Re-ID: Rank-1/Rank-k, mAP and false association rate.
- Traffic/crowd: count error, density error where calibrated, event precision/recall/F1 and false alerts per camera-hour.
- Search: Precision@K, Recall@K and retrieval latency.
- System: throughput/FPS, end-to-end latency, CPU/GPU use and concurrent camera capacity.

All reported results must identify dataset/version, split, hardware, model version and configuration. Proposed metrics or targets are not completed results.

## Development safety and data governance

Process only authorized video. Minimize retention of personally identifiable data, restrict access to plate/person data, log evidence access, and define retention/deletion rules before real-world deployment. This research prototype is not a certified evidentiary system.

## Current prototype endpoints

See the endpoint list below. These currently cover health, model configuration, single-video upload, job status, frame detections and job progress. They do not yet implement the full synopsis.
