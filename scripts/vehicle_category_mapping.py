"""Map UVH-26 vehicle classes into VISIONNEX operational categories."""

import argparse
import pandas as pd

CATEGORY_MAP = {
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


def map_categories(input_path, output_path):
    df = pd.read_csv(input_path)

    required = {"object_type", "stable_class"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    df["vehicle_category"] = df["stable_class"]
    vehicle_mask = df["object_type"].eq("vehicle")
    mapped = df.loc[vehicle_mask, "stable_class"].map(CATEGORY_MAP)

    if mapped.isna().any():
        unknown = sorted(
            df.loc[vehicle_mask, "stable_class"][mapped.isna()]
            .dropna().unique().tolist()
        )
        raise ValueError(f"Unmapped vehicle classes: {unknown}")

    df.loc[vehicle_mask, "vehicle_category"] = mapped
    df.loc[df["object_type"].eq("person"), "vehicle_category"] = "Person"
    df.loc[df["object_type"].eq("traffic_light"), "vehicle_category"] = "Traffic Light"

    df.to_csv(output_path, index=False)

    summary = (
        df.groupby(["object_type", "vehicle_category"])
        .size()
        .reset_index(name="detection_records")
    )
    print("Saved:", output_path)
    print(summary.to_string(index=False))
    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    map_categories(args.input, args.output)
