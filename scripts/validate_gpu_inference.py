#!/usr/bin/env python3
"""GPU smoke test for the VISIONNEX native hybrid detector.

Run from the repository root after preparing DAMO-YOLO and placing the UVH-26
checkpoint locally. This test uses the real model weights and a user-supplied
authorized video; it does not download or fabricate model checkpoints.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import cv2
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.hybrid_detector import HybridDetector  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, help="Path to an authorized test video")
    parser.add_argument("--vehicle-weights", default=os.getenv(
        "VISIONNEX_VEHICLE_WEIGHTS", "./backend/models/UVH-26-MV-DAMO-YOLO-L.pth"))
    parser.add_argument("--damo-repo", default=os.getenv(
        "VISIONNEX_DAMO_REPO", "./third_party/DAMO-YOLO"))
    parser.add_argument("--damo-config", default=os.getenv(
        "VISIONNEX_DAMO_CONFIG", "./third_party/DAMO-YOLO/configs/uvh26_damoyolo_L.py"))
    parser.add_argument("--people-model", default=os.getenv("VISIONNEX_PEOPLE_MODEL", "yolo26x.pt"))
    parser.add_argument("--max-frames", type=int, default=30)
    args = parser.parse_args()

    video = Path(args.video).expanduser().resolve()
    if not video.is_file():
        raise FileNotFoundError(f"Test video not found: {video}")
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable. Select a GPU runtime and install CUDA-enabled PyTorch.")

    gpu = torch.cuda.get_device_name(0)
    print(f"GPU: {gpu}")
    print(f"PyTorch: {torch.__version__} | CUDA runtime: {torch.version.cuda}")
    print(f"Vehicle checkpoint: {Path(args.vehicle_weights).resolve()}")
    print(f"DAMO repo: {Path(args.damo_repo).resolve()}")
    print(f"DAMO config: {Path(args.damo_config).resolve()}")
    print(f"People model: {args.people_model}")

    start_load = time.perf_counter()
    detector = HybridDetector(
        vehicle_weights=args.vehicle_weights,
        damo_repo=args.damo_repo,
        damo_config=args.damo_config,
        people_model_path=args.people_model,
        vehicle_conf=0.25,
        people_conf=0.30,
        signal_conf=0.25,
        vehicle_nms_iou=0.85,
        tracker_activation=0.25,
        lost_track_buffer=45,
        people_imgsz=960,
        device="cuda",
    )
    load_seconds = time.perf_counter() - start_load
    print(f"Both detector streams loaded in {load_seconds:.2f}s")

    detector.reset_trackers()
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV could not open test video: {video}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    frames = 0
    total_detections = 0
    types_seen: set[str] = set()
    vehicle_tracks: set[int] = set()
    person_tracks: set[int] = set()
    inference_seconds = 0.0
    try:
        while frames < args.max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            started = time.perf_counter()
            detections = detector.predict(frame)
            inference_seconds += time.perf_counter() - started
            frames += 1
            total_detections += len(detections)
            for item in detections:
                types_seen.add(item.object_type)
                if item.track_id is not None and item.object_type == "vehicle":
                    vehicle_tracks.add(item.track_id)
                if item.track_id is not None and item.object_type == "person":
                    person_tracks.add(item.track_id)
    finally:
        cap.release()

    if frames == 0:
        raise RuntimeError("No readable frames were processed.")
    if not types_seen.intersection({"vehicle", "person", "traffic_light"}):
        raise RuntimeError("No supported object detections were returned; inspect the video and model outputs.")

    report = {
        "status": "PASS",
        "gpu": gpu,
        "pytorch": torch.__version__,
        "cuda_runtime": torch.version.cuda,
        "video": str(video),
        "video_fps": fps,
        "frames_processed": frames,
        "model_load_seconds": round(load_seconds, 3),
        "inference_seconds_total": round(inference_seconds, 3),
        "inference_fps": round(frames / inference_seconds, 3) if inference_seconds else None,
        "detection_records": total_detections,
        "object_types_seen": sorted(types_seen),
        "unique_vehicle_track_ids": len(vehicle_tracks),
        "unique_person_track_ids": len(person_tracks),
        "track_id_sets_are_independent": vehicle_tracks.isdisjoint(person_tracks),
        "note": "Smoke-test evidence only; not a detection-accuracy benchmark or cross-camera Re-ID validation.",
    }
    print(json.dumps(report, indent=2))
    if not report["track_id_sets_are_independent"]:
        raise RuntimeError("Vehicle and person track ID sets overlap; inspect tracker separation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
