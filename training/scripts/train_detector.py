#!/usr/bin/env python3
"""Fine-tune a YOLO detector on a verified Ultralytics-format dataset."""
from __future__ import annotations

import argparse
from pathlib import Path

import yaml
from ultralytics import YOLO


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="Dataset YAML path")
    parser.add_argument("--model", default="yolo11n.pt", help="Pretrained weights or model YAML")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--device", default="0", help="0 for first CUDA GPU, cpu for CPU")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--project", default="runs/detect")
    parser.add_argument("--name", default="visionnex_indian_detector")
    args = parser.parse_args()

    data = Path(args.data).expanduser().resolve()
    if not data.is_file():
        raise SystemExit(f"Dataset YAML not found: {data}")
    cfg = yaml.safe_load(data.read_text(encoding="utf-8"))
    if not cfg.get("train") or not cfg.get("val") or not cfg.get("names"):
        raise SystemExit("Dataset YAML must define train, val and names.")

    model = YOLO(args.model)
    model.train(
        data=str(data),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        workers=args.workers,
        device=args.device,
        seed=args.seed,
        deterministic=True,
        project=args.project,
        name=args.name,
        pretrained=True,
        plots=True,
        save=True,
        patience=10,
    )


if __name__ == "__main__":
    main()
