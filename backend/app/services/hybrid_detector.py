"""Native DAMO-YOLO + YOLO26x hybrid detector used by VISIONNEX.

Vehicle inference intentionally uses the same native DAMO Infer API as the
validated Colab notebook and the original UVH-26 .pth checkpoint. It does not
route the DAMO checkpoint through Ultralytics or require an ONNX conversion.
"""
from __future__ import annotations

import importlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import supervision as sv
import torch
from torchvision.ops import nms
from ultralytics import YOLO

UVH26_CLASSES = [
    "Hatchback", "Sedan", "SUV", "MUV", "Bus", "Truck",
    "Three-wheeler", "Two-wheeler", "LCV", "Mini-bus",
    "Tempo-traveller", "Bicycle", "Van", "Others",
]
VEHICLE_CATEGORY = {
    "Hatchback": "Car", "Sedan": "Car", "SUV": "Car", "MUV": "Car",
    "Three-wheeler": "Three-wheeler", "Two-wheeler": "Two-wheeler",
    "Bus": "Bus", "Mini-bus": "Bus", "Tempo-traveller": "Bus",
    "Truck": "Truck", "LCV": "LCV / Van", "Van": "LCV / Van",
    "Bicycle": "Bicycle", "Others": "Other",
}


@dataclass(frozen=True)
class HybridDetection:
    object_type: str
    class_id: int
    class_name: str
    confidence: float
    xyxy: tuple[float, float, float, float]
    track_id: int | None


def _as_numpy(value: Any, dtype: Any = np.float32) -> np.ndarray:
    if torch.is_tensor(value):
        value = value.detach().cpu().numpy()
    return np.asarray(value, dtype=dtype)


class HybridDetector:
    """Native UVH-26 vehicle detector + YOLO26x people/signals + ByteTrack."""

    def __init__(
        self,
        vehicle_weights: str,
        damo_repo: str,
        damo_config: str,
        people_model_path: str = "yolo26x.pt",
        vehicle_conf: float = 0.25,
        people_conf: float = 0.30,
        signal_conf: float = 0.25,
        vehicle_nms_iou: float = 0.85,
        tracker_activation: float = 0.25,
        lost_track_buffer: int = 45,
        frame_rate: int = 30,
        people_imgsz: int = 960,
        device: str | None = None,
    ) -> None:
        if isinstance(device, str):
            device = device.strip() or None
        self.vehicle_weights = Path(vehicle_weights).expanduser().resolve()
        self.damo_repo = Path(damo_repo).expanduser().resolve()
        self.damo_config = Path(damo_config).expanduser().resolve()
        people_path = Path(people_model_path).expanduser()
        people_model_ref = (
            str(people_path.resolve()) if people_path.exists()
            else people_model_path
        )
        for label, path in (
            ("UVH-26 checkpoint", self.vehicle_weights),
            ("DAMO-YOLO repository", self.damo_repo),
            ("UVH-26 DAMO config", self.damo_config),
        ):
            if not path.exists():
                raise FileNotFoundError(f"{label} not found: {path}")

        if self.damo_repo.as_posix() not in sys.path:
            sys.path.insert(0, self.damo_repo.as_posix())
        os.chdir(self.damo_repo)

        # The notebook patched this constructor because the upstream demo
        # parsed checkpoint suffixes incorrectly for .pth files.
        self._ensure_pth_checkpoint_support()

        from damo.config.base import parse_config
        from tools.demo import Infer

        config = parse_config(str(self.damo_config))
        damo_device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        output_dir = Path.cwd() / "outputs" / "visionnex"
        output_dir.mkdir(parents=True, exist_ok=True)
        self.vehicle = Infer(
            config,
            infer_size=[640, 640],
            device=damo_device,
            output_dir=str(output_dir),
            ckpt=str(self.vehicle_weights),
        )
        self.vehicle_class_names = list(self.vehicle.class_names)
        if [str(x) for x in self.vehicle_class_names] != UVH26_CLASSES:
            raise ValueError(
                "Loaded DAMO checkpoint/config does not expose the expected "
                f"UVH-26 class order. Received: {self.vehicle_class_names}"
            )

        self.people = YOLO(people_model_ref)
        self.vehicle_conf = float(vehicle_conf)
        self.people_conf = float(people_conf)
        self.signal_conf = float(signal_conf)
        self.vehicle_nms_iou = float(vehicle_nms_iou)
        self.people_imgsz = int(people_imgsz)
        if device is None:
            self.device = 0 if torch.cuda.is_available() else "cpu"
        elif str(device).lower() in {"cuda", "cuda:0", "0"}:
            self.device = 0
        elif str(device).lower().startswith("cuda:"):
            self.device = int(str(device).split(":", 1)[1])
        else:
            self.device = device
        self.tracker_activation = float(tracker_activation)
        self.lost_track_buffer = int(lost_track_buffer)
        self.frame_rate = int(frame_rate)
        self.reset_trackers()

        names = self.people.names
        self.person_ids = {
            int(k) for k, v in names.items() if str(v).lower() == "person"
        }
        self.traffic_light_ids = {
            int(k) for k, v in names.items()
            if str(v).lower() == "traffic light"
        }
        if 0 not in self.person_ids or 9 not in self.traffic_light_ids:
            raise ValueError("YOLO26x COCO model must expose Person=0 and Traffic Light=9.")

    @staticmethod
    def _ensure_pth_checkpoint_support() -> None:
        """Apply the exact .pth suffix fix used by the working Colab notebook."""
        demo_path = Path("tools/demo.py")
        source = demo_path.read_text(encoding="utf-8")
        old = """        self.ckpt_path = ckpt
        suffix = ckpt.split('.')[-1]
        if suffix == 'onnx':
            self.engine_type = 'onnx'
        elif suffix == 'trt':
            self.engine_type = 'tensorRT'
        elif suffix in ['pt', 'pth']:
            self.engine_type = 'torch'
"""
        new = """        self.ckpt_path = ckpt
        if not ckpt:
            raise ValueError("Checkpoint path is missing. Supply --engine.")
        suffix = os.path.splitext(str(ckpt))[1].lower()
        if suffix == '.onnx':
            self.engine_type = 'onnx'
        elif suffix == '.trt':
            self.engine_type = 'tensorRT'
        elif suffix in ['.pt', '.pth']:
            self.engine_type = 'torch'
        else:
            raise ValueError(f"Unsupported checkpoint extension: {suffix}")
"""
        if old in source:
            demo_path.write_text(source.replace(old, new, 1), encoding="utf-8")
            importlib.invalidate_caches()
        elif "suffix = os.path.splitext(str(ckpt))[1].lower()" not in source:
            # Do not guess at an unknown upstream source revision.
            raise RuntimeError(
                "DAMO tools/demo.py differs from the version supported by "
                "the VISIONNEX .pth compatibility patch. Check the DAMO repo revision."
            )

    def reset_trackers(self) -> None:
        """Start clean, independent vehicle and person tracks for each video."""
        self.vehicle_tracker = sv.ByteTrack(
            track_activation_threshold=self.tracker_activation,
            lost_track_buffer=self.lost_track_buffer,
            frame_rate=self.frame_rate,
        )
        self.person_tracker = sv.ByteTrack(
            track_activation_threshold=self.tracker_activation,
            lost_track_buffer=self.lost_track_buffer,
            frame_rate=self.frame_rate,
        )

    @staticmethod
    def _empty_detections() -> sv.Detections:
        return sv.Detections(
            xyxy=np.empty((0, 4), dtype=np.float32),
            confidence=np.empty((0,), dtype=np.float32),
            class_id=np.empty((0,), dtype=np.int32),
        )

    @staticmethod
    def _track_id(value: Any) -> int | None:
        if value is None:
            return None
        return int(value)

    def predict(self, frame: np.ndarray) -> list[HybridDetection]:
        if frame is None or frame.ndim != 3:
            raise ValueError("predict() expects a valid BGR image frame.")

        output: list[HybridDetection] = []

        # A. Native UVH-26 DAMO-YOLO-L vehicle predictions.
        boxes, scores, class_ids = self.vehicle.forward(frame)
        boxes = _as_numpy(boxes).reshape(-1, 4)
        scores = _as_numpy(scores).reshape(-1)
        class_ids = _as_numpy(class_ids, np.int32).reshape(-1)
        if not (len(boxes) == len(scores) == len(class_ids)):
            raise RuntimeError("DAMO returned mismatched boxes/scores/classes.")

        valid = scores >= self.vehicle_conf
        boxes, scores, class_ids = boxes[valid], scores[valid], class_ids[valid]
        valid_class = (class_ids >= 0) & (class_ids < len(UVH26_CLASSES))
        boxes, scores, class_ids = boxes[valid_class], scores[valid_class], class_ids[valid_class]

        if len(boxes):
            keep = nms(
                torch.as_tensor(boxes, dtype=torch.float32),
                torch.as_tensor(scores, dtype=torch.float32),
                iou_threshold=self.vehicle_nms_iou,
            ).cpu().numpy()
            boxes, scores, class_ids = boxes[keep], scores[keep], class_ids[keep]
            vehicle_detections = sv.Detections(
                xyxy=boxes.astype(np.float32),
                confidence=scores.astype(np.float32),
                class_id=class_ids.astype(np.int32),
            )
        else:
            vehicle_detections = self._empty_detections()

        tracked_vehicles = self.vehicle_tracker.update_with_detections(vehicle_detections)
        if tracked_vehicles.tracker_id is not None:
            for box, score, class_id, track_id in zip(
                tracked_vehicles.xyxy,
                tracked_vehicles.confidence,
                tracked_vehicles.class_id,
                tracked_vehicles.tracker_id,
            ):
                raw_name = UVH26_CLASSES[int(class_id)]
                output.append(HybridDetection(
                    object_type="vehicle",
                    class_id=int(class_id),
                    class_name=raw_name,
                    confidence=float(score),
                    xyxy=tuple(float(v) for v in box),
                    track_id=self._track_id(track_id),
                ))

        # B. YOLO26x COCO person + traffic-light predictions.
        result = self.people.predict(
            source=frame,
            classes=[0, 9],
            conf=min(self.people_conf, self.signal_conf),
            imgsz=self.people_imgsz,
            device=self.device,
            verbose=False,
        )[0]

        person_boxes, person_scores = [], []
        signal_rows: list[tuple[np.ndarray, float]] = []
        if result.boxes is not None:
            for box in result.boxes:
                class_id = int(box.cls.item())
                score = float(box.conf.item())
                xyxy = box.xyxy[0].detach().cpu().numpy().astype(np.float32)
                if class_id in self.person_ids and score >= self.people_conf:
                    person_boxes.append(xyxy)
                    person_scores.append(score)
                elif class_id in self.traffic_light_ids and score >= self.signal_conf:
                    signal_rows.append((xyxy, score))

        if person_boxes:
            person_detections = sv.Detections(
                xyxy=np.asarray(person_boxes, dtype=np.float32),
                confidence=np.asarray(person_scores, dtype=np.float32),
                class_id=np.zeros(len(person_boxes), dtype=np.int32),
            )
        else:
            person_detections = self._empty_detections()

        tracked_people = self.person_tracker.update_with_detections(person_detections)
        if tracked_people.tracker_id is not None:
            for box, score, track_id in zip(
                tracked_people.xyxy,
                tracked_people.confidence,
                tracked_people.tracker_id,
            ):
                output.append(HybridDetection(
                    object_type="person",
                    class_id=0,
                    class_name="Person",
                    confidence=float(score),
                    xyxy=tuple(float(v) for v in box),
                    track_id=self._track_id(track_id),
                ))

        # Traffic lights are object detections only; state/color is not inferred.
        for box, score in signal_rows:
            output.append(HybridDetection(
                object_type="traffic_light",
                class_id=9,
                class_name="Traffic Light",
                confidence=score,
                xyxy=tuple(float(v) for v in box),
                track_id=None,
            ))

        return output
