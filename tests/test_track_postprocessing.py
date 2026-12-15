import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.track_postprocessing import build_track_labels


def row(kind, track, name, confidence=0.5):
    return {
        "object_type": kind,
        "track_id": track,
        "class_name": name,
        "confidence": confidence,
    }


def test_majority_stabilization_and_vehicle_category_mapping():
    rows = [
        row("vehicle", 7, "Sedan", 0.7),
        row("vehicle", 7, "Hatchback", 0.6),
        row("vehicle", 7, "Sedan", 0.8),
        row("person", 7, "Person", 0.9),
    ]
    labels = build_track_labels(rows, "sample.mp4")
    assert labels[("vehicle", 7)]["stable_class"] == "Sedan"
    assert labels[("vehicle", 7)]["display_class"] == "Car"
    assert labels[("person", 7)]["display_class"] == "Person"


def test_tie_break_uses_summed_confidence():
    rows = [
        row("vehicle", 9, "Truck", 0.4),
        row("vehicle", 9, "LCV", 0.9),
    ]
    labels = build_track_labels(rows, "sample.mp4")
    assert labels[("vehicle", 9)]["stable_class"] == "LCV"
    assert labels[("vehicle", 9)]["display_class"] == "LCV / Van"


def test_notebook_manual_correction_is_scoped_to_reference_video_and_vehicle_stream():
    rows = [
        row("vehicle", 113, "LCV", 0.9),
        row("vehicle", 113, "Mini-bus", 0.8),
        row("person", 113, "Person", 0.9),
    ]
    labels = build_track_labels(rows, "Indian Traffic CCTV.mp4")
    assert labels[("vehicle", 113)]["stable_class"] == "Three-wheeler"
    assert labels[("vehicle", 113)]["verification_status"] == "manually_verified"
    assert labels[("person", 113)]["display_class"] == "Person"

    other_video = build_track_labels(rows, "another_video.mp4")
    assert other_video[("vehicle", 113)]["verification_status"] == "automatic_majority"
    assert other_video[("vehicle", 113)]["stable_class"] == "LCV"
