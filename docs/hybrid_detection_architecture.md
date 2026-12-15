# VISIONNEX Hybrid Detection Pipeline

## Two-model architecture

VISIONNEX uses two independent detector streams on each video frame:

1. **Vehicle stream — UVH-26 DAMO-YOLO-L**: 14 Indian vehicle classes, consolidated into eight operational categories: Car, Three-wheeler, Two-wheeler, Bus, Truck, LCV / Van, Bicycle and Other.
2. **People/signal stream — YOLO26x (COCO)**: filters output to Person and Traffic Light. Person detections are tracked; traffic-light detections are returned without tracking. A traffic-light box does not determine red/amber/green state.

Each detector has an independent persistent ByteTrack state. Track IDs are local to a video job and are not cross-camera identities. Every stored detection has an object_type field to avoid class-ID collisions between models.

## Required model artifacts

The UVH-26 DAMO checkpoint used in the Colab experiments is a native DAMO .pth checkpoint. It is **not** directly loadable by Ultralytics. Export it from the matching DAMO-YOLO repository/configuration as an end-to-end ONNX or TensorRT engine with NMS included. The engine must expose the official 14 UVH-26 classes in this exact index order:

0 Hatchback, 1 Sedan, 2 SUV, 3 MUV, 4 Bus, 5 Truck, 6 Three-wheeler, 7 Two-wheeler, 8 LCV, 9 Mini-bus, 10 Tempo-traveller, 11 Bicycle, 12 Van, 13 Others.

The adapter uses Ultralytics' ONNX/TensorRT loading path. It validates that there are 14 classes and validates meaningful labels when the export retains them. If the export contains numeric-only class names, its exporter must preserve the documented UVH-26 index order.

YOLO26x loads from yolo26x.pt by default. Ultralytics may download it on first use. Keep all model files outside Git.

## Configuration

Set these environment variables (see backend/.env.example):

- VISIONNEX_VEHICLE_MODEL: path to exported UVH-26 DAMO end-to-end ONNX/TensorRT engine.
- VISIONNEX_PEOPLE_MODEL: yolo26x.pt by default.
- VISIONNEX_VEHICLE_CONF: 0.25.
- VISIONNEX_PEOPLE_CONF: 0.30.
- VISIONNEX_SIGNAL_CONF: 0.25.
- VISIONNEX_IOU: 0.50.

The backend API now uses this hybrid detector for uploaded videos. The API's model endpoint reports both detector streams and their configured thresholds.

## Evaluation caveats

- Thresholds are research starting values, not validated optimal settings.
- The Colab experiment used a custom class-agnostic vehicle NMS step. This API integration does not apply class-agnostic NMS across the combined model outputs. Compare precision/recall and crowded-scene visualizations before choosing a production NMS policy.
- Track IDs are not globally unique physical identities. Cross-camera Re-ID is not implemented.
- UVH-26 is an image detection dataset, not a synchronized multi-camera tracking benchmark.
- Traffic-light detection is not traffic-state classification.
- No accuracy claim is made by this integration. Evaluate on held-out Indian CCTV footage using per-class precision/recall/AP, IDF1/HOTA, fragmentation and ID-switch diagnostics.

## Safety and data governance

Use only video you are authorized to process. This research prototype is not a certified surveillance or evidentiary system.
