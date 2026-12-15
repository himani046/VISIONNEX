from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from stabilize_tracks import stabilize
from vehicle_category_mapping import map_categories


def test_stabilization_keeps_person_and_vehicle_track_ids_separate(tmp_path):
    source = tmp_path / "tracked.csv"
    output = tmp_path / "stable.csv"
    pd.DataFrame([
        {"object_type": "vehicle", "track_id": 113, "class_name": "LCV", "confidence": 0.8},
        {"object_type": "vehicle", "track_id": 113, "class_name": "Three-wheeler", "confidence": 0.7},
        {"object_type": "person", "track_id": 113, "class_name": "Person", "confidence": 0.9},
    ]).to_csv(source, index=False)

    result = stabilize(source, output, [("vehicle", "113", "Three-wheeler")])

    vehicle = result[result.object_type == "vehicle"]
    person = result[result.object_type == "person"]
    assert set(vehicle.stable_class) == {"Three-wheeler"}
    assert set(vehicle.verification_status) == {"manually_verified"}
    assert set(person.stable_class) == {"Person"}
    assert set(person.verification_status) == {"automatic_majority"}


def test_category_mapping_preserves_non_vehicle_labels_and_writes_summary(tmp_path):
    source = tmp_path / "stable.csv"
    output = tmp_path / "categorized.csv"
    summary_path = tmp_path / "summary.csv"
    pd.DataFrame([
        {"object_type": "vehicle", "stable_class": "Hatchback"},
        {"object_type": "vehicle", "stable_class": "Three-wheeler"},
        {"object_type": "person", "stable_class": "Person"},
        {"object_type": "traffic_light", "stable_class": "Traffic Light"},
    ]).to_csv(source, index=False)

    result = map_categories(source, output, summary_path)

    assert result.vehicle_category.tolist() == [
        "Car", "Three-wheeler", "Person", "Traffic Light"
    ]
    assert summary_path.exists()
    summary = pd.read_csv(summary_path)
    assert int(summary.detection_records.sum()) == 4
