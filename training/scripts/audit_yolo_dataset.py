#!/usr/bin/env python3
"""Audit a YOLO detection dataset without modifying source files."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import yaml

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="Path to Ultralytics dataset YAML")
    args = parser.parse_args()
    config_path = Path(args.data).expanduser().resolve()
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    root = Path(cfg.get("path", config_path.parent))
    if not root.is_absolute():
        root = (config_path.parent / root).resolve()
    names = cfg.get("names")
    if isinstance(names, list):
        valid_classes = set(range(len(names)))
        class_names = {i: name for i, name in enumerate(names)}
    elif isinstance(names, dict):
        class_names = {int(k): v for k, v in names.items()}
        valid_classes = set(class_names)
    else:
        raise SystemExit("Dataset YAML must define names as a list or mapping.")

    print(f"Dataset root: {root}")
    print(f"Classes ({len(class_names)}): {class_names}")
    errors = 0
    for split in ("train", "val", "test"):
        entry = cfg.get(split)
        if not entry:
            print(f"{split}: not configured")
            continue
        entries = entry if isinstance(entry, list) else [entry]
        images: list[Path] = []
        for item in entries:
            p = Path(item)
            p = p if p.is_absolute() else root / p
            if p.is_dir():
                images.extend(x for x in p.rglob("*") if x.suffix.lower() in IMAGE_EXTS)
            elif p.is_file() and p.suffix.lower() == ".txt":
                for line in p.read_text(encoding="utf-8").splitlines():
                    q = Path(line.strip())
                    if q:
                        images.append(q if q.is_absolute() else p.parent / q)
            else:
                print(f"ERROR {split}: path does not exist or is unsupported: {p}")
                errors += 1

        split_counts = Counter()
        missing_labels = 0
        malformed = 0
        out_of_range = 0
        for image in images:
            label = image.parent.parent / "labels" / (image.stem + ".txt")
            if not label.exists():
                missing_labels += 1
                continue
            for line_no, line in enumerate(label.read_text(encoding="utf-8").splitlines(), 1):
                parts = line.split()
                if len(parts) != 5:
                    malformed += 1
                    continue
                try:
                    cls = int(float(parts[0]))
                    coords = [float(x) for x in parts[1:]]
                except ValueError:
                    malformed += 1
                    continue
                if cls not in valid_classes:
                    out_of_range += 1
                if any(v < 0 or v > 1 for v in coords):
                    malformed += 1
                split_counts[cls] += 1

        print(
            f"{split}: images={len(images)}, missing_labels={missing_labels}, "
            f"malformed_rows={malformed}, unknown_classes={out_of_range}, "
            f"objects={sum(split_counts.values())}"
        )
        for cls, count in sorted(split_counts.items()):
            print(f"  {cls} ({class_names.get(cls, 'UNKNOWN')}): {count}")
        errors += malformed + out_of_range

    if errors:
        print(f"Audit completed with {errors} issue(s).")
        return 1
    print("Audit completed. Review missing labels and split integrity before training.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
