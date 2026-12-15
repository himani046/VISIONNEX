"""Kaggle GPU entrypoint for VISIONNEX batch processing.

Input dataset layout:
  videos/<video_id>/<original_filename>
  models/UVH-26-MV-DAMO-YOLO-L.pth
  models/yolo26x.pt
  manifest.json

The controller attaches the input dataset as the only dataset source. This script
clones the public VISIONNEX main branch for its detector code/config and writes
machine-readable JSONL outputs under /kaggle/working/results.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

INPUT_ROOT = Path("/kaggle/input")
WORK_ROOT = Path("/kaggle/working")
RESULTS = WORK_ROOT / "results"
RESULTS.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")


def run(command: list[str], cwd: Path | None = None) -> None:
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def main() -> None:
    started = time.time()
    input_dirs = [p for p in INPUT_ROOT.iterdir() if p.is_dir()]
    if not input_dirs:
        raise RuntimeError("No Kaggle input dataset was mounted.")
    dataset = input_dirs[0]
    manifest_path = dataset / "manifest.json"
    if not manifest_path.exists():
        raise RuntimeError(f"manifest.json not found in {dataset}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    repo = WORK_ROOT / "VISIONNEX"
    run(["git", "clone", "--depth", "1", "https://github.com/himani046/VISIONNEX.git", str(repo)])
    sys.path.insert(0, str(repo / "backend"))
    run(["pip", "install", "-q", "-r", "backend/requirements.txt"], cwd=repo)
    run(["pip", "install", "-q", "-r", "third_party/DAMO-YOLO/requirements.txt"], cwd=repo)

    import cv2
    import torch
    from app.services.hybrid_detector import HybridDetector

    vehicle_weights = dataset / "models" / "UVH-26-MV-DAMO-YOLO-L.pth"
    people_weights = dataset / "models" / "yolo26x.pt"
    if not vehicle_weights.exists() or not people_weights.exists():
        raise RuntimeError("Both model weights must be present in the staged dataset.")

    detector = HybridDetector(
        vehicle_weights=str(vehicle_weights),
        damo_repo=str(repo / "third_party" / "DAMO-YOLO"),
        damo_config=str(repo / "third_party" / "DAMO-YOLO" / "configs" / "uvh26_damoyolo_L.py"),
        people_model_path=str(people_weights),
        vehicle_conf=0.25,
        people_conf=0.30,
        signal_conf=0.25,
        vehicle_nms_iou=0.85,
        tracker_activation=0.25,
        lost_track_buffer=45,
        people_imgsz=960,
        device="cuda:0" if torch.cuda.is_available() else "cpu",
    )

    detections_path = RESULTS / "detections.jsonl"
    video_status_path = RESULTS / "video_status.jsonl"
    total_videos = len(manifest["videos"])
    completed = failed = 0
    with detections_path.open("w", encoding="utf-8") as detections_out, video_status_path.open("w", encoding="utf-8") as status_out:
        for index, item in enumerate(manifest["videos"], start=1):
            video_id = item["video_id"]
            video_path = dataset / item["relative_path"]
            video_started = time.time()
            frame_count = processed_frames = detection_count = 0
            try:
                cap = cv2.VideoCapture(str(video_path))
                if not cap.isOpened():
                    raise RuntimeError("OpenCV could not open the input video.")
                frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                fps = float(cap.get(cv2.CAP_PROP_FPS) or 0) or 25.0
                detector.reset_trackers()
                frame_index = 0
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    for detection in detector.predict(frame):
                        x1, y1, x2, y2 = detection.xyxy
                        detections_out.write(json.dumps({
                            "video_id": video_id,
                            "frame": frame_index,
                            "timestamp_sec": frame_index / fps,
                            "track_id": detection.track_id,
                            "class_id": detection.class_id,
                            "object_type": detection.object_type,
                            "class_name": detection.class_name,
                            "confidence": detection.confidence,
                            "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                        }) + "\n")
                        detection_count += 1
                    frame_index += 1
                    processed_frames += 1
                cap.release()
                completed += 1
                state = "completed"
                error = None
            except Exception as exc:
                try:
                    cap.release()
                except Exception:
                    pass
                failed += 1
                state = "failed"
                error = str(exc)
            status = {
                "video_id": video_id,
                "filename": item["filename"],
                "status": state,
                "processed_frames": processed_frames,
                "total_frames": frame_count,
                "detection_count": detection_count,
                "error": error,
                "elapsed_sec": round(time.time() - video_started, 2),
                "completed_videos": completed,
                "failed_videos": failed,
                "total_videos": total_videos,
            }
            status_out.write(json.dumps(status) + "\n")
            status_out.flush()
            detections_out.flush()
            print(json.dumps({"batch_progress": index, "total_videos": total_videos, "video": status}), flush=True)

    write_json(RESULTS / "batch_status.json", {
        "status": "completed" if failed == 0 else ("partial" if completed else "failed"),
        "total_videos": total_videos,
        "completed_videos": completed,
        "failed_videos": failed,
        "elapsed_sec": round(time.time() - started, 2),
    })


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        write_json(RESULTS / "batch_status.json", {
            "status": "failed", "error": str(exc), "traceback": traceback.format_exc(),
        })
        raise
