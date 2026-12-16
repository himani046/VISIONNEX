"""Kaggle GPU entrypoint for VISIONNEX batch processing.

Input dataset layout (the Kaggle mount may add one or more parent directories):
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
import subprocess
import sys
import time
import traceback
from pathlib import Path

INPUT_ROOT = Path("/kaggle/input")
WORK_ROOT = Path("/kaggle/working")
RESULTS = WORK_ROOT / "results"
RESULTS.mkdir(parents=True, exist_ok=True)
LOG_EVERY_FRAMES = 50


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")


def run(command: list[str], cwd: Path | None = None) -> None:
    print(f"[setup] Running: {' '.join(command[:3])} ...", flush=True)
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def locate_dataset() -> tuple[Path, dict]:
    """Find the staged manifest regardless of Kaggle's dataset mount nesting."""
    if not INPUT_ROOT.exists():
        raise RuntimeError(f"Kaggle input mount does not exist: {INPUT_ROOT}")

    candidates = sorted(INPUT_ROOT.rglob("manifest.json"))
    if not candidates:
        mounted = [str(p.relative_to(INPUT_ROOT)) for p in INPUT_ROOT.rglob("*") if p.is_file()]
        preview = mounted[:40]
        raise RuntimeError(
            f"manifest.json not found anywhere under {INPUT_ROOT}. "
            f"Mounted files (first {len(preview)}): {preview}"
        )

    valid = []
    for path in candidates:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict) and isinstance(payload.get("videos"), list):
            valid.append((path, payload))

    if len(valid) != 1:
        locations = [str(path) for path, _ in valid]
        raise RuntimeError(
            f"Expected exactly one valid VISIONNEX manifest under {INPUT_ROOT}; "
            f"found {len(valid)}: {locations}"
        )

    manifest_path, manifest = valid[0]
    dataset_root = manifest_path.parent
    required = [
        dataset_root / "models" / "UVH-26-MV-DAMO-YOLO-L.pth",
        dataset_root / "models" / "yolo26x.pt",
    ]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise RuntimeError(
            f"Manifest found at {manifest_path}, but required model files are missing: {missing}"
        )

    for item in manifest["videos"]:
        relative = item.get("relative_path")
        if not relative or not (dataset_root / relative).is_file():
            raise RuntimeError(
                f"Video file listed in manifest is missing: video_id={item.get('video_id')} "
                f"path={relative!r} dataset_root={dataset_root}"
            )

    return dataset_root, manifest


# The controller replaces this placeholder in an isolated submission copy
# before pushing the Kaggle script kernel. Keep it in this code file because
# Kaggle does not guarantee uploading arbitrary neighboring files.
EXPECTED_BATCH = None  # replaced by controller before Kaggle push


def validate_expected_batch(manifest: dict) -> None:
    """Reject a stale mounted dataset before installing dependencies or loading models."""
    expected = EXPECTED_BATCH
    if not isinstance(expected, dict):
        raise RuntimeError(
            "Expected batch identity was not embedded in the pushed worker script."
        )
    expected_batch_id = expected.get("batch_id")
    actual_batch_id = manifest.get("batch_id")
    expected_ids = set(expected.get("video_ids") or [])
    actual_ids = {item.get("video_id") for item in manifest.get("videos", [])}
    if actual_batch_id != expected_batch_id or actual_ids != expected_ids:
        raise RuntimeError(
            "STALE KAGGLE DATASET REJECTED before inference: "
            f"expected batch={expected_batch_id!r}, video_ids={sorted(expected_ids)}; "
            f"mounted batch={actual_batch_id!r}, video_ids={sorted(actual_ids)}."
        )
    print(
        f"[input-validation] Fresh dataset confirmed: batch={actual_batch_id} "
        f"chunk={expected.get('chunk_index')} videos={len(actual_ids)}",
        flush=True,
    )


def main() -> None:
    started = time.time()
    print("[startup] VISIONNEX Kaggle worker starting.", flush=True)
    dataset, manifest = locate_dataset()
    validate_expected_batch(manifest)
    print(
        f"[input] batch_id={manifest.get('batch_id')}; dataset_root={dataset}; "
        f"videos={len(manifest['videos'])}; manifest={dataset / 'manifest.json'}",
        flush=True,
    )
    for item in manifest["videos"]:
        video_path = dataset / item["relative_path"]
        print(
            f"[input-video] video_id={item['video_id']} filename={item['filename']!r} "
            f"relative_path={item['relative_path']!r} size_bytes={video_path.stat().st_size}",
            flush=True,
        )

    repo = WORK_ROOT / "VISIONNEX"
    run(["git", "clone", "--depth", "1", "https://github.com/himani046/VISIONNEX.git", str(repo)])
    sys.path.insert(0, str(repo / "backend"))
    run(["pip", "install", "-q", "-r", "backend/requirements.txt"], cwd=repo)
    run(["pip", "install", "-q", "-r", "third_party/DAMO-YOLO/requirements.txt"], cwd=repo)

    import cv2
    import torch
    from app.services.hybrid_detector import HybridDetector

    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle GPU is unavailable: torch.cuda.is_available() returned False.")
    print(f"[gpu] CUDA available: {torch.cuda.is_available()}", flush=True)
    print(f"[gpu] Device: {torch.cuda.get_device_name(0)}", flush=True)

    vehicle_weights = dataset / "models" / "UVH-26-MV-DAMO-YOLO-L.pth"
    people_weights = dataset / "models" / "yolo26x.pt"
    print("[models] Loading UVH-26 DAMO-YOLO-L and YOLO26x. This can take several minutes.", flush=True)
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
        device="cuda:0",
    )
    print("[models] Both detector models initialized; trackers ready.", flush=True)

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
            cap = None
            try:
                cap = cv2.VideoCapture(str(video_path))
                if not cap.isOpened():
                    raise RuntimeError(f"OpenCV could not open input video: {video_path}")
                frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                fps = float(cap.get(cv2.CAP_PROP_FPS) or 0) or 25.0
                print(f"[video {index}/{total_videos}] Started: {item['filename']} | frames={frame_count} | fps={fps:.2f}", flush=True)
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
                    if processed_frames % LOG_EVERY_FRAMES == 0:
                        detections_out.flush()
                        elapsed = max(time.time() - video_started, 0.001)
                        print(
                            f"[video {index}/{total_videos}] Progress: {processed_frames}/{frame_count or '?'} "
                            f"frames | detections={detection_count} | fps={processed_frames / elapsed:.2f}",
                            flush=True,
                        )
                cap.release()
                cap = None
                completed += 1
                state = "completed"
                error = None
            except Exception as exc:
                if cap is not None:
                    cap.release()
                failed += 1
                state = "failed"
                error = str(exc)
                print(f"[video {index}/{total_videos}] FAILED: {error}", flush=True)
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

    batch_result = {
        "batch_id": manifest.get("batch_id"),
        "status": "completed" if failed == 0 else ("partial" if completed else "failed"),
        "total_videos": total_videos,
        "completed_videos": completed,
        "failed_videos": failed,
        "elapsed_sec": round(time.time() - started, 2),
    }
    write_json(RESULTS / "batch_status.json", batch_result)
    print(f"[complete] {json.dumps(batch_result)}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        failure = {"status": "failed", "error": str(exc), "traceback": traceback.format_exc()}
        write_json(RESULTS / "batch_status.json", failure)
        print(f"[fatal] {json.dumps(failure)}", flush=True)
        raise
