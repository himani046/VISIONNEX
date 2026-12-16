"""Research-only Adaptive Reliability-Aware Temporal Classification (ARATC).

Consumes persisted VISIONNEX detection exports; does not alter detector/ByteTrack.
ARATC weights each observation by detector confidence and local temporal agreement.
This is a proposed experimental method, not a validated novelty or trained model.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED = {"job_id", "frame", "track_id", "object_type", "class_name", "confidence"}


def _majority(g: pd.DataFrame) -> str:
    ranked = g.groupby("class_name").agg(n=("class_name", "size"), conf=("confidence", "sum"))
    ranked = ranked.reset_index().sort_values(
        ["n", "conf", "class_name"], ascending=[False, False, True], kind="stable"
    )
    return str(ranked.iloc[0]["class_name"])


def _local_agreement(labels: list[str], radius: int) -> np.ndarray:
    values = np.zeros(len(labels), dtype=float)
    for i, label in enumerate(labels):
        lo, hi = max(0, i-radius), min(len(labels), i+radius+1)
        neighborhood = labels[lo:hi]
        values[i] = sum(x == label for x in neighborhood) / len(neighborhood)
    return values


def classify_track(g: pd.DataFrame, gamma: float = 1.0, beta: float = 1.0,
                   radius: int = 2) -> tuple[str, str]:
    ordered = g.sort_values("frame", kind="stable").copy()
    labels = ordered["class_name"].astype(str).tolist()
    conf = ordered["confidence"].astype(float).clip(0, 1).to_numpy()
    agreement = _local_agreement(labels, radius)
    # Confidence power controls detector-score sensitivity; agreement power
    # rewards observations supported by their local temporal neighborhood.
    weights = np.power(np.maximum(conf, 1e-8), gamma) * np.power(
        np.maximum(agreement, 1e-8), beta
    )
    scores: dict[str, float] = {}
    for label, weight in zip(labels, weights):
        scores[label] = scores.get(label, 0.0) + float(weight)
    winner = sorted(scores, key=lambda label: (-scores[label], label))[0]
    return winner, json.dumps(scores, sort_keys=True)


def transition_rate(g: pd.DataFrame, prediction_col: str) -> float:
    changes = 0
    pairs = 0
    for _, track in g.groupby(["job_id", "object_type", "track_id"], dropna=False):
        s = track.sort_values("frame", kind="stable")[prediction_col].astype(str)
        if len(s) > 1:
            changes += int(s.ne(s.shift()).iloc[1:].sum())
            pairs += len(s)-1
    return changes / pairs if pairs else 0.0


def run(input_csv: str, output_dir: str, gamma: float = 1.0,
        beta: float = 1.0, radius: int = 2, min_observations: int = 2) -> dict:
    started = time.perf_counter()
    df = pd.read_csv(input_csv)
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"Missing required VISIONNEX columns: {sorted(missing)}")
    df = df[df["track_id"].notna()].copy()
    df["confidence"] = pd.to_numeric(df["confidence"], errors="raise").clip(0, 1)
    df["framewise_class"] = df["class_name"].astype(str)
    keys = ["job_id", "object_type", "track_id"]
    df["majority_class"] = ""
    df["aratc_class"] = ""
    df["aratc_class_scores"] = ""

    for _, idx in df.groupby(keys, dropna=False, sort=False).groups.items():
        g = df.loc[idx].sort_values("frame", kind="stable")
        if len(g) < min_observations:
            # Preserve the detector prediction for short tracks; do not silently
            # claim a temporal estimate from a single observation.
            winner = str(g.iloc[-1]["class_name"])
            scores = json.dumps({winner: float(g.iloc[-1]["confidence"])})
        else:
            winner, scores = classify_track(g, gamma=gamma, beta=beta, radius=radius)
        majority = _majority(g)
        df.loc[idx, "majority_class"] = majority
        df.loc[idx, "aratc_class"] = winner
        df.loc[idx, "aratc_class_scores"] = scores

    metrics = {
        "observations": int(len(df)),
        "tracks": int(df[keys].drop_duplicates().shape[0]),
        "parameters": {"gamma": gamma, "beta": beta, "local_window_radius": radius,
                       "min_observations": min_observations},
        "class_transition_rate": {
            "framewise": transition_rate(df, "framewise_class"),
            "majority_track_label": transition_rate(df, "majority_class"),
            "aratc_track_label": transition_rate(df, "aratc_class"),
        },
        "runtime_seconds": time.perf_counter() - started,
        "accuracy_metrics": None,
        "accuracy_note": "No independently verified ground-truth labels supplied; accuracy/F1 are not reported.",
        "interpretation": "Transition rate measures within-track label stability, not classification correctness.",
    }
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "aratc_observations.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True, help="CSV exported from VISIONNEX detections.")
    p.add_argument("--output", default="aratc_results")
    p.add_argument("--gamma", type=float, default=1.0)
    p.add_argument("--beta", type=float, default=1.0)
    p.add_argument("--radius", type=int, default=2)
    p.add_argument("--min-observations", type=int, default=2)
    a = p.parse_args()
    print(json.dumps(run(a.input, a.output, a.gamma, a.beta, a.radius, a.min_observations), indent=2))


if __name__ == "__main__":
    main()
