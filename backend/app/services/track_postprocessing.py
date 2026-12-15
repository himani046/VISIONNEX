"""Track-level label stabilization and VISIONNEX operational category mapping.

This module runs only on persisted detections; it never invokes either detector
or ByteTrack. Raw frame-level predictions remain unchanged in SQLite.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

VEHICLE_CATEGORY = {
    "Hatchback": "Car",
    "Sedan": "Car",
    "SUV": "Car",
    "MUV": "Car",
    "Three-wheeler": "Three-wheeler",
    "Two-wheeler": "Two-wheeler",
    "Bus": "Bus",
    "Mini-bus": "Bus",
    "Tempo-traveller": "Bus",
    "Truck": "Truck",
    "LCV": "LCV / Van",
    "Van": "LCV / Van",
    "Bicycle": "Bicycle",
    "Others": "Other",
}


def build_track_labels(rows: list[Any], source_filename: str = "") -> dict[tuple[str, int], dict[str, Any]]:
    """Return majority labels grouped by object type + local track ID.

    Ties are resolved by summed confidence, matching the notebook workflow.
    The only notebook-confirmed manual correction is vehicle Track 113 in the
    specific 'Indian Traffic CCTV.mp4' experiment. It never affects person 113
    or a different uploaded video.
    """
    grouped: dict[tuple[str, int], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        track_id = row["track_id"]
        if track_id is None:
            continue
        key = (str(row["object_type"]), int(track_id))
        grouped[key][str(row["class_name"])].append(float(row["confidence"]))

    labels: dict[tuple[str, int], dict[str, Any]] = {}
    for key, classes in grouped.items():
        ranked = sorted(
            classes.items(),
            key=lambda item: (len(item[1]), sum(item[1]), item[0]),
            reverse=True,
        )
        stable_class, scores = ranked[0]
        total = sum(len(values) for values in classes.values())
        consistency = len(scores) / total if total else 1.0
        status = "automatic_majority"
        if (
            key == ("vehicle", 113)
            and PathName(source_filename) == "Indian Traffic CCTV.mp4"
        ):
            stable_class = "Three-wheeler"
            status = "manually_verified"
        category = VEHICLE_CATEGORY.get(stable_class, stable_class) if key[0] == "vehicle" else stable_class
        labels[key] = {
            "stable_class": stable_class,
            "display_class": category,
            "class_consistency": consistency,
            "verification_status": status,
        }
    return labels


def PathName(value: str) -> str:
    # Windows uploads can be rendered on Linux and vice versa.
    return str(value).replace("\\", "/").rsplit("/", 1)[-1]
