# VISIONNEX Hybrid Detection Pipeline

This document records the implementation actually exercised in the Colab notebook. The vehicle checkpoint remains the original native DAMO .pth; no ONNX conversion is required or assumed.

## Two-model architecture

### 1. Indian vehicle stream — UVH-26 DAMO-YOLO-L

- Repository implementation: DAMO-YOLO Infer class from tools/demo.py.
- Checkpoint: official UVH-26-MV-DAMO-YOLO-L.pth.
- Config: configs/uvh26_damoyolo_L.py, derived from damoyolo_tinynasL45_L.py.
- Input inference size: 640 × 640.
- Confidence threshold: 0.25.
- Class-agnostic duplicate suppression: torchvision.ops.nms, IoU threshold 0.85.
- The original 14 labels are retained in detection records.

UVH-26 class order:
0 Hatchback, 1 Sedan, 2 SUV, 3 MUV, 4 Bus, 5 Truck, 6 Three-wheeler, 7 Two-wheeler, 8 LCV, 9 Mini-bus, 10 Tempo-traveller, 11 Bicycle, 12 Van, 13 Others.

Operational post-processing categories:
- Car: Hatchback, Sedan, SUV, MUV
- Three-wheeler
- Two-wheeler
- Bus: Bus, Mini-bus, Tempo-traveller
- Truck
- LCV / Van: LCV, Van
- Bicycle
- Other: Others

The category mapping does not change the detector's trained labels.

### 2. Person and signal stream — YOLO26x (COCO)

- Model: yolo26x.pt.
- Selected COCO classes: Person (0) and Traffic Light (9).
- Inference image size: 960.
- Person confidence threshold: 0.30.
- Traffic-light object confidence threshold: 0.25.
- Other COCO classes are discarded.
- Traffic-light boxes are not signal-state recognition; red/amber/green state is not inferred.

### 3. Fusion and tracking

The streams are fused into typed detection records. The notebook applies class-agnostic vehicle NMS only to DAMO vehicle boxes; it does not suppress person boxes against vehicles. Independent supervision==0.30.0 ByteTrack instances process vehicle and person detections. Traffic lights remain untracked object detections.

ByteTrack settings from the notebook:
- track_activation_threshold=0.25
- lost_track_buffer=45
- frame_rate=30

Track IDs are scoped to one video/job and object type. They are not cross-camera identities. The backend resets both trackers for each uploaded video job.

### 4. Track-level labels

The analysis pipeline retains the original frame prediction, computes a majority stable_class per (object_type, track_id), and applies a manually verified correction only to vehicle Track 113 (Three-wheeler). Person Track 113 remains Person. verification_status distinguishes automatic majority labels from this manual correction.

### 5. Colab experiment reference

The recorded full-video experiment used a 2,936-frame, 30 FPS, 854 × 480, 97.87-second clip. It processed every frame and reported:
- 70,768 raw vehicle predictions before NMS.
- 48,495 retained vehicle detections after NMS.
- 24,193 person detection instances.
- 2,693 traffic-light detection instances.
- 7.47 average processing FPS for the hybrid detection pass.

The separate ByteTrack pass reported:
- 2,936 frames processed.
- 392 observed vehicle track IDs.
- 375 observed person track IDs.
- 64,251 tracked records: 38,940 vehicle, 22,618 person and 2,693 traffic-light records.

These are results from the recorded test clip, not general accuracy metrics. Track-ID counts are not verified unique physical-object counts.

### 6. Required local artifacts and setup

The DAMO-YOLO source, Apache-2.0 license, NOTICE and UVH-26 configuration are committed under `third_party/DAMO-YOLO/`. Large model checkpoints are not committed:
- UVH-26 .pth checkpoint: backend/models/UVH-26-MV-DAMO-YOLO-L.pth
- YOLO26x weights: yolo26x.pt or a local path.
- Vendored DAMO repository: third_party/DAMO-YOLO
- Tracked UVH-26 config: third_party/DAMO-YOLO/configs/uvh26_damoyolo_L.py

Prepare DAMO source and its UVH-26 config:

    python scripts/prepare_damo_yolo.py --repo-dir third_party/DAMO-YOLO

Install the DAMO repository requirements after installing a PyTorch/torchvision build compatible with the machine's CUDA/CPU runtime:

    pip install -r third_party/DAMO-YOLO/requirements.txt

Then configure backend/.env from backend/.env.example. The API loads the native .pth checkpoint using DAMO's Infer class and YOLO26x through Ultralytics.

### 7. Evaluation and scope limitations

- Confidence and NMS thresholds are experiment settings, not proven optimal values.
- NMS IoU 0.85 was the selected notebook setting; lower values may suppress nearby real vehicles and require visual validation.
- No detection accuracy claim is made without a labelled held-out test set.
- ByteTrack IDs can fragment or switch; they are not unique vehicle/person identities.
- UVH-26 is an image dataset, not a synchronized multi-camera identity benchmark.
- Cross-camera Re-ID, camera registration, traffic-signal state classification, event recognition, ANPR/OCR and evidence chain-of-custody are not implemented by this detector.

Use only video you are authorized to process. This is a research prototype, not a certified surveillance or evidentiary system.


### 8. Video rendering uses notebook post-processing

The annotated-video renderer operates on the already persisted SQLite detections. It does not rerun either detector or ByteTrack.

Before drawing boxes, it groups observations by (object_type, track_id), computes the majority raw class, and breaks ties by summed confidence. This keeps vehicle Track 113 separate from person Track 113. Vehicle labels are then mapped to the eight operational categories (for example, Sedan/Hatchback/SUV/MUV become Car). Raw per-frame class_name and confidence remain unchanged in SQLite for auditability.

The notebook's manually inspected correction (vehicle Track 113 = Three-wheeler) is applied only when the uploaded source filename is exactly Indian Traffic CCTV.mp4. It never changes person Track 113 and is not applied to other filenames. Other tracks are marked automatic_majority; the special track is marked manually_verified. Class consistency is the fraction of observations on that track matching its majority class.

The annotated-video POST endpoint always regenerates the MP4, preventing an older render with raw labels from being reused after this renderer update. The frontend's existing Generate Annotated Video action invokes that endpoint.

This stabilization reduces frame-to-frame label flicker. It does not remove false-positive boxes (for example, road markings or drain grilles); those require a separately validated spatial/temporal false-positive filter and must not be silently hidden by changing the notebook's detector thresholds.
