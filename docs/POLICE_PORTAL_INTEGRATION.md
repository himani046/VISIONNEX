# VISIONNEX owner and police portals

## Routes
- `/owner`: public camera-owner submission form.
- `/police`: restricted police operations portal.
- Existing `/` research console remains unchanged.

## Backend
- `POST /api/v1/portal/camera-submissions`: submit camera for review.
- `GET /api/v1/portal/camera-submissions`: police-only review queue.
- `POST /api/v1/portal/camera-submissions/{id}/review`: approve/reject; approval creates a STANDBY camera in the existing registry.
- `GET /api/v1/portal/crowd`: person detections grouped by processed frame.
- `GET /api/v1/portal/anpr`: searchable ANPR records.
- `POST /api/v1/portal/anpr/records`: insert a plate observation from a validated OCR worker or human review workflow.
- `GET /api/v1/portal/retrieval`: structured observation search.
- `GET /api/v1/portal/audit`: audit trail.

Set `VISIONNEX_POLICE_API_KEY` on the API host and enter the same key in the police portal. This is a temporary single-key prototype gate, not production authentication. Deploy behind HTTPS and replace with OIDC/SSO, individual accounts, RBAC, secret storage and rate limits before operational use.

## Important current limitations
- The existing project processes uploaded videos. This integration does not magically create RTSP ingestion or a 24/7 live camera streaming service.
- The crowd endpoint reports person detections per processed frame. Calibrated density requires camera calibration, defined regions and consistent sampling.
- The ANPR dashboard stores and searches OCR records, but an ANPR model/OCR worker is not included in the existing detector. Plate records must come from a separately validated OCR worker or review process. Do not treat this as automatic plate recognition until that worker is integrated and evaluated.
- The intelligent retrieval endpoint searches persisted detector observations. It does not claim cross-camera identity or semantic natural-language retrieval.
- Video/plate access must be governed by lawful authority, retention policy, consent, audit, and human review. Do not expose RTSP credentials in frontend code.
