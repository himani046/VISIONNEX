# VISIONNEX Cross-Camera Re-ID — First Working Prototype

## What this adds

This module preserves the existing inference path:

1. Native UVH-26 DAMO-YOLO-L detects vehicles.
2. YOLO26x detects people and traffic lights.
3. Independent ByteTrack trackers produce local track IDs per uploaded video job.
4. Cross-camera Re-ID operates on crops sampled from those persisted local tracks.

The first version exposes a reviewable candidate-matching workflow for both `vehicle` and `person`.

## Appearance descriptor

The prototype uses torchvision ImageNet-pretrained ResNet-50 with its classification head removed. Multiple crops are sampled across each local track, transformed with the official ResNet-50 preprocessing, L2-normalized, and averaged into one track descriptor. Candidate descriptors are compared using cosine similarity.

**Research limitation:** this is a generic ImageNet appearance descriptor, not a vehicle-ReID-trained or person-ReID-trained embedding network. Similarity ranks candidates; it does not prove identity. The threshold must be tuned on a labelled, held-out multi-camera dataset. A later research milestone should replace this baseline with separately trained/evaluated vehicle and person Re-ID encoders.

## Workflow

1. Register/approve at least two cameras.
2. Upload a video for each camera through `POST /api/v1/videos`, setting the correct `camera_id`.
3. Wait until both jobs are `completed`. The source video must still exist on the backend because the Re-ID endpoint samples crops from it.
4. Open `POST /api/v1/reid/candidates` in Swagger UI.
5. Supply a source job, one or more target jobs, and `object_type` = `vehicle` or `person`. The endpoint excludes jobs from the same camera and returns ranked candidate pairs.
6. Visually verify a candidate in the source footage and target footage.
7. Confirm the pair through `POST /api/v1/reid/links`. The API assigns a persistent `VEH-...` or `PER-...` global ID to both local tracks.
8. Retrieve confirmed identities through `GET /api/v1/reid/identities`.

All Re-ID endpoints require the existing `X-Police-Key` prototype key.

## API examples

### Find vehicle candidates

```json
{
  "source_job_id": "SOURCE_JOB_UUID",
  "target_job_ids": ["TARGET_JOB_UUID"],
  "object_type": "vehicle",
  "min_similarity": 0.78,
  "sample_count": 5,
  "max_tracks_per_job": 250,
  "top_k": 10
}
```

### Find person candidates

Use the same request with `"object_type": "person"`. Person and vehicle galleries are kept separate.

### Confirm a reviewed match

```json
{
  "object_type": "vehicle",
  "source_job_id": "SOURCE_JOB_UUID",
  "source_track_id": 21,
  "target_job_id": "TARGET_JOB_UUID",
  "target_track_id": 8,
  "confirmed_by": "operator"
}
```

The response returns one global ID shared by the two local tracks. A later confirmed link can extend an existing global identity.

## Important limitations

- Local ByteTrack IDs remain unchanged and scoped to a job. Global IDs are stored as a separate association layer.
- The system does not automatically merge candidate identities. Operator confirmation is required to reduce false identity merges.
- This first version uses appearance similarity only. Camera topology, travel-time windows, entry/exit zones and synchronized capture timestamps are not yet used.
- Uploading the same scene from different cameras is required to test cross-camera matching. Two unrelated videos cannot establish Re-ID quality.
- ResNet-50 ImageNet features can confuse visually similar vehicles or people, and appearance changes across viewpoint, lighting, occlusion and distance. Do not interpret a cosine score as a calibrated probability.
- The pretrained ResNet-50 weights are downloaded by torchvision on first use and cached outside the repository. The backend needs network access for this first download unless the weights are already cached.
- The source video must remain available locally on the backend for crop extraction. Ephemeral hosting storage is not suitable for durable Re-ID galleries.
- Evaluate separately for vehicles and people using labelled cross-camera pairs and metrics such as mAP, Rank-1, precision/recall and false-match rate before making research performance claims.
- Use only authorized footage and apply appropriate privacy, retention and access controls. This is a research prototype, not a certified identity system.

## Suggested next research milestone

Train/evaluate a vehicle-specific encoder on VeRi-776/CityFlow and a person-specific encoder on a suitable person Re-ID benchmark. Add camera topology and calibrated travel-time constraints, then evaluate against manually labelled cross-camera track pairs.
