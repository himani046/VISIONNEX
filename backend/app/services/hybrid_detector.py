"""VISIONNEX two-stream detector: UVH-26 vehicle model + YOLO26x people/signals.

The vehicle model must be exported from the trained UVH-26 DAMO-YOLO-L
checkpoint to an Ultralytics-compatible ONNX/TensorRT engine. Do not point
Ultralytics at the original DAMO .pth checkpoint: it is not a YOLO-format
checkpoint. The person model is a separate COCO-trained YOLO26x model.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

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


@dataclass
class HybridDetection:
    object_type: str
    class_id: int
    class_name: str
    confidence: float
    xyxy: tuple[float, float, float, float]
    track_id: int | None


class HybridDetector:
    """Runs independent vehicle and person/signal models and trackers."""

    def __init__(
        self,
        vehicle_model_path: str,
        people_model_path: str = "yolo26x.pt",
        vehicle_conf: float = 0.25,
        people_conf: float = 0.30,
        signal_conf: float = 0.25,
        iou: float = 0.50,
        device: str | None = None,
    ) -> None:
        vehicle_path = Path(vehicle_model_path).expanduser()
        if not vehicle_model_path or not vehicle_path.exists():
            raise FileNotFoundError(
                "UVH-26 DAMO vehicle engine not found. Export the trained "
                "DAMO-YOLO-L checkpoint to an Ultralytics-compatible "
                "end-to-end ONNX/TensorRT engine and set "
                "VISIONNEX_VEHICLE_MODEL to that file. The raw .pth file "
                "cannot be loaded by Ultralytics."
            )
        self.vehicle = YOLO(str(vehicle_path))
        self.people = YOLO(people_model_path)
        self.vehicle_conf = vehicle_conf
        self.people_conf = people_conf
        self.signal_conf = signal_conf
        self.iou = iou
        self.device = device

        names = self.vehicle.names
        values = list(names.values()) if isinstance(names, dict) else list(names)
        normalized = [str(x).strip().lower() for x in values]
        expected = [x.lower() for x in UVH26_CLASSES]
        if len(values) != 14:
            raise ValueError(
                "Vehicle engine must expose exactly 14 outputs for UVH-26. "
                f"Received {len(values)} classes: {values}"
            )
        # Some exported ONNX engines omit label strings and expose numeric
        # names only. In that case, the export contract must preserve UVH-26
        # index order; meaningful labels, when present, are checked strictly.
        if normalized != [str(i) for i in range(14)] and normalized != expected:
            raise ValueError(
                "Vehicle engine class labels/order do not match UVH-26. "
                f"Received: {values}"
            )

        people_names = self.people.names
        self.person_ids = {
            int(k) for k, v in people_names.items()
            if str(v).lower() == "person"
        }
        self.traffic_light_ids = {
            int(k) for k, v in people_names.items()
            if str(v).lower() == "traffic light"
        }
        if not self.person_ids:
            raise ValueError("People model has no COCO 'person' class.")
        if not self.traffic_light_ids:
            raise ValueError("People model has no COCO 'traffic light' class.")

    @staticmethod
    def _track_id(box: Any) -> int | None:
        if box.id is None:
            return None
        return int(box.id.item())

    def predict(self, frame: Any) -> list[HybridDetection]:
        """Infer one frame. Vehicle and people trackers remain independent."""
        output: list[HybridDetection] = []
        common = {
            "persist": True, "tracker": "bytetrack.yaml",
            "iou": self.iou, "verbose": False,
        }
        if self.device:
            common["device"] = self.device

        vehicle_result = self.vehicle.track(
            frame, conf=self.vehicle_conf, **common
        )[0]
        if vehicle_result.boxes is not None:
            for box in vehicle_result.boxes:
                cls_id = int(box.cls.item())
                if not 0 <= cls_id < len(UVH26_CLASSES):
                    continue
                raw_name = UVH26_CLASSES[cls_id]
                output.append(HybridDetection(
                    object_type="vehicle",
                    class_id=cls_id,
                    class_name=VEHICLE_CATEGORY[raw_name],
                    confidence=float(box.conf.item()),
                    xyxy=tuple(float(v) for v in box.xyxy[0].tolist()),
                    track_id=self._track_id(box),
                ))

        people_result = self.people.track(
            frame, conf=min(self.people_conf, self.signal_conf), **common
        )[0]
        if people_result.boxes is not None:
            for box in people_result.boxes:
                cls_id = int(box.cls.item())
                if cls_id in self.person_ids:
                    object_type, label, threshold = "person", "Person", self.people_conf
                elif cls_id in self.traffic_light_ids:
                    object_type, label, threshold = "traffic_light", "Traffic Light", self.signal_conf
                else:
                    continue
                score = float(box.conf.item())
                if score < threshold:
                    continue
                output.append(HybridDetection(
                    object_type=object_type,
                    class_id=cls_id,
                    class_name=label,
                    confidence=score,
                    xyxy=tuple(float(v) for v in box.xyxy[0].tolist()),
                    track_id=self._track_id(box) if object_type == "person" else None,
                ))
        return output
