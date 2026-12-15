#!/usr/bin/env python3
"""Create stable track labels without mixing vehicle/person tracker IDs.

Manual corrections are explicit CLI inputs so a correction from one test clip
is never silently applied to another camera or video.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def track_key(value: object) -> str:
    if pd.isna(value):
        return ""
    try:
        number = float(value)
        if number.is_integer():
            return str(int(number))
    except (TypeError, ValueError):
        pass
    return str(value)


def parse_override(value: str) -> tuple[str, str, str]:
    parts = value.split(":", 2)
    if len(parts) != 3:
        raise argparse.ArgumentTypeError(
            "Expected object_type:track_id:class_name, e.g. vehicle:113:Three-wheeler"
        )
    return parts[0].strip(), track_key(parts[1]), parts[2].strip()


def stabilize(input_path: Path, output_path: Path, overrides: list[tuple[str, str, str]]) -> pd.DataFrame:
    df = pd.read_csv(input_path)
    required = {"object_type", "track_id", "class_name", "confidence"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    # Preserve the raw frame-level model label and all original columns.
    if "original_class" not in df.columns:
        df["original_class"] = df["class_name"]
    df["stable_class"] = df["class_name"]
    df["class_consistency"] = 1.0
    df["verification_status"] = "automatic_majority"

    # Include camera/job keys whenever available so local tracker IDs from
    # separate videos or cameras can never be merged accidentally.
    group_columns = [
        column for column in ("camera_id", "job_id", "object_type", "track_id")
        if column in df.columns
    ]
    group_columns = [column for column in group_columns if column != "track_id"] + ["track_id"]
    valid = df["track_id"].notna()

    for _, group in df.loc[valid].groupby(group_columns, dropna=False, sort=False):
        counts = (
            group.groupby("class_name", dropna=False)
            .agg(observations=("class_name", "size"), confidence_sum=("confidence", "sum"))
            .reset_index()
            .sort_values(["observations", "confidence_sum"], ascending=False, kind="stable")
        )
        winner = str(counts.iloc[0]["class_name"])
        consistency = float(counts.iloc[0]["observations"] / len(group))
        df.loc[group.index, "stable_class"] = winner
        df.loc[group.index, "class_consistency"] = consistency

    for object_type, track_id, class_name in overrides:
        mask = (
            df["object_type"].eq(object_type)
            & df["track_id"].map(track_key).eq(track_id)
        )
        if not mask.any():
            raise ValueError(f"Manual override track not found: {object_type}:{track_id}")
        # If camera/job columns exist, require this track ID to resolve to
        # exactly one local track; otherwise the override is ambiguous.
        if any(column in df.columns for column in ("camera_id", "job_id")):
            distinct_groups = df.loc[mask, [c for c in ("camera_id", "job_id") if c in df.columns]].drop_duplicates()
            if len(distinct_groups) > 1:
                raise ValueError(
                    f"Override {object_type}:{track_id} matches multiple camera/job tracks. "
                    "Filter the input to one video or extend the override with a camera/job selector."
                )
        df.loc[mask, "stable_class"] = class_name
        df.loc[mask, "verification_status"] = "manually_verified"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"Saved: {output_path}")
    print("\nTrack summary:")
    summary = (
        df.loc[valid]
        .groupby(["object_type", "track_id"], dropna=False)
        .agg(
            stable_class=("stable_class", "first"),
            class_consistency=("class_consistency", "first"),
            observations=("track_id", "size"),
            verification_status=("verification_status", "first"),
        )
    )
    print(summary.groupby("object_type").size().to_string())
    print("\nManual corrections:", int((df["verification_status"] == "manually_verified").sum()))
    return df


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--verified-track", action="append", type=parse_override, default=[],
        help="Manual correction: object_type:track_id:class_name. Repeat as needed.",
    )
    args = parser.parse_args()
    stabilize(Path(args.input), Path(args.output), args.verified_track)


if __name__ == "__main__":
    main()
