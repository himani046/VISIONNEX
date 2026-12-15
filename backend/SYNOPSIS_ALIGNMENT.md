# VISIONNEX Backend — Synopsis-Aligned Implementation

VISIONNEX is a unified AI framework for cross-camera tracking, event intelligence and evidence retrieval. This backend is built in staged, testable milestones against the approved project synopsis.

## Synopsis-to-implementation contract

1. Camera registration and geo-tagging.
2. Authorized video collection and processing.
3. Traffic intelligence.
4. Smart crowd intelligence.
5. Cross-camera intelligence using appearance, timestamps and camera locations.
6. Real-time event alerts.
7. Intelligent video search.
8. Evidence retrieval with timestamp, camera location and detected-object details.

## Current implementation status

| Capability | Status | Evidence / remaining work |
|---|---|---|
| Video ingestion | Prototype implemented | Authorized recorded-video upload, validation, job status and progress |
| Vehicle detection | Colab experiment validated; backend integration committed, API runtime validation pending | Native UVH-26 DAMO-YOLO-L .pth checkpoint and 14-class configuration |
| Person detection | Colab experiment validated; backend integration committed, API runtime validation pending | YOLO26x COCO Person class, confidence 0.30 |
| Traffic-light object detection | Colab experiment validated; backend integration committed, API runtime validation pending | YOLO26x COCO Traffic Light class, confidence 0.25; no signal-state recognition |
| Vehicle duplicate suppression | Colab experiment validated; backend integration committed | Class-agnostic torchvision NMS, IoU 0.85 |
| Within-video tracking | Colab experiment validated; backend integration committed, API runtime validation pending | Independent ByteTrack streams for vehicle and person; IDs local to a video job |
| Track label stabilization | Offline analysis implemented | Majority class per (object_type, track_id); vehicle Track 113 manually verified as Three-wheeler |
| Operational vehicle categories | Offline analysis implemented | Eight consolidated categories; original and stable class fields retained |
| Camera registry + geo-tagging | Not implemented | Stable camera IDs, coordinates, metadata and camera-to-video association |
| Traffic intelligence | Partial | Detection/tracks exist; flow, occupancy, counting lines and congestion analytics remain |
| Crowd intelligence | Not implemented | Person density, movement and calibrated anomaly rules |
| Cross-camera Re-ID | Not implemented | Appearance embeddings plus temporal/geospatial candidate association and evaluation |
| ANPR | Not implemented | Indian plate detection, OCR and confidence handling |
| Event intelligence | Not implemented | Explainable event rules, severity, alert lifecycle and linked evidence |
| Intelligent search | Not implemented | Filters by camera, time, object, vehicle and event |
| Evidence retrieval | Not implemented | Clip extraction, metadata, access audit and integrity manifest |
| Central dashboard integration | Partial | REST/WebSocket job progress only; synopsis workflows remain |

Do not describe a capability as implemented until its code, API, tests and end-to-end workflow exist. Do not represent a local ByteTrack ID as a cross-camera identity.

## Required architecture

Camera Registry + Geo-tagging → Authorized Video Ingestion → OpenCV/FFmpeg → UVH-26 DAMO vehicle detection + YOLO26x person/signal detection → camera-local ByteTrack → Traffic and Crowd Analytics → Cross-camera Re-ID → Event Intelligence → Search and Evidence Retrieval → Centralized Dashboard.

ANPR/OCR is an additional vehicle intelligence signal. PostgreSQL/PostGIS is the intended spatial data layer; FAISS or pgvector can support visual similarity search. SQLite is currently prototype-only.

## Implementation order and acceptance gates

### Milestone 1 — Ingestion and camera foundation
- Camera registry: stable camera ID, name, latitude/longitude, location, metadata and status.
- Associate every video job with a registered camera or mark it as an unregistered test source.
- Persist camera ID, source timestamp and frame timestamp with each observation.
- Acceptance: create/list/update camera; upload a clip against a camera; retrieve observations with camera and timestamps.

### Milestone 2 — Detection, tracking and traffic/crowd analytics
- Preserve the notebook-validated hybrid detector and independent ByteTrack settings.
- Add virtual counting lines/regions, traffic flow, occupancy and congestion thresholds.
- Add crowd counts, density and movement summaries; density requires calibration/ROI.
- Acceptance: held-out per-camera evaluation with documented detection, tracking and event metrics.

### Milestone 3 — Cross-camera association
- Evaluate vehicle Re-ID embeddings on identity-labelled multi-camera sequences.
- Match candidates using appearance, elapsed time, camera topology/geography and optional ANPR agreement.
- Persist candidate score, factors, model version and review state. Never present a candidate as certain identity.
- Acceptance: Rank-1/mAP, IDF1/HOTA where applicable and false association rate.

### Milestone 4 — Event intelligence and alerts
- Begin with explainable rules over detections/trajectories: congestion and configured incident cues.
- Do not claim accident or suspicious-activity recognition without event-labelled data and validation.
- Alerts carry event type, severity, camera, location, timestamps, tracks and evidence references.
- Acceptance: event precision/recall/F1 and false alerts per camera-hour.

### Milestone 5 — Search and evidence retrieval
- Structured search by camera, time, object, track/candidate and event.
- Optional vector similarity search only after embedding validation.
- Extract context clips with timestamps, camera metadata and integrity hashes; add access audit.
- Acceptance: Precision@K, Recall@K, retrieval latency, clip correctness and integrity verification.

### Milestone 6 — Dashboard and deployment
- Integrate camera map, analytics, movement history, alerts, search and evidence review.
- Replace SQLite with PostgreSQL/PostGIS and BackgroundTasks with a worker/queue architecture.
- Add authentication, authorization, retention controls, observability and deployment tests.

## Evaluation policy

- Detection: precision, recall, mAP50, mAP50–95 and latency.
- Tracking: IDF1, HOTA, MOTA, ID switches and fragmentation.
- Re-ID: Rank-1/Rank-k, mAP and false association rate.
- Traffic/crowd: count error, calibrated density error, event precision/recall/F1 and false alerts per camera-hour.
- Search: Precision@K, Recall@K and latency.
- System: throughput, end-to-end latency, resource use and concurrent camera capacity.

Notebook results describe one 2,936-frame test clip and are not general accuracy claims. Every reported result must name dataset/version, split, hardware, model and configuration.

## Dataset and safety policy

Use Indian data for primary domain adaptation and Indian held-out evaluation. Do not mix identity IDs across datasets or leak cameras/sequences across train/test splits. Process only authorized video, minimize retention of personally identifiable data, restrict access to plate/person data, log evidence access, and define retention/deletion rules before deployment. This research prototype is not a certified evidentiary system.
