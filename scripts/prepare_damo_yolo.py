#!/usr/bin/env python3
"""Prepare the external DAMO-YOLO checkout and UVH-26 config for VISIONNEX.

This reproduces the setup performed in the validated Colab notebook. It does
not download model weights; place the official UVH-26 .pth checkpoint locally.
"""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

REPO_URL = "https://github.com/tinyvision/DAMO-YOLO.git"
CLASSES = [
    "Hatchback", "Sedan", "SUV", "MUV", "Bus", "Truck",
    "Three-wheeler", "Two-wheeler", "LCV", "Mini-bus",
    "Tempo-traveller", "Bicycle", "Van", "Others",
]


def run(command: list[str], cwd: Path | None = None) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-dir", default="third_party/DAMO-YOLO")
    args = parser.parse_args()

    repo = Path(args.repo_dir).expanduser().resolve()
    if not repo.exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", REPO_URL, str(repo)])
    if not (repo / "tools/demo.py").exists():
        raise FileNotFoundError(f"Not a DAMO-YOLO checkout: {repo}")

    source_config = repo / "configs/damoyolo_tinynasL45_L.py"
    target_config = repo / "configs/uvh26_damoyolo_L.py"
    if not source_config.exists():
        raise FileNotFoundError(source_config)

    config = source_config.read_text(encoding="utf-8")
    config, count = re.subn(
        r"(['\"]num_classes['\"]\s*:\s*)80\b",
        r"\g<1>14",
        config,
        count=1,
    )
    if count != 1:
        raise RuntimeError("Could not safely change DAMO head from 80 to 14 classes.")

    assignment = "self.dataset.class_names = " + repr(CLASSES)
    config, count = re.subn(
        r"self\.dataset\.class_names\s*=\s*\[.*?\]",
        assignment,
        config,
        count=1,
        flags=re.DOTALL,
    )
    if count != 1:
        raise RuntimeError("Could not safely install the UVH-26 class-name list.")
    target_config.write_text(config, encoding="utf-8")

    demo = repo / "tools/demo.py"
    source = demo.read_text(encoding="utf-8")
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
        demo.write_text(source.replace(old, new, 1), encoding="utf-8")
    elif "suffix = os.path.splitext(str(ckpt))[1].lower()" not in source:
        raise RuntimeError(
            "Upstream tools/demo.py has changed; inspect it before applying "
            "the .pth compatibility patch."
        )

    classes_file = repo / "uvh_classes.txt"
    classes_file.write_text("\n".join(CLASSES) + "\n", encoding="utf-8")
    print("DAMO-YOLO prepared:", repo)
    print("UVH-26 config:", target_config)
    print("UVH-26 classes:", classes_file)
    print("Place UVH-26-MV-DAMO-YOLO-L.pth at your configured model path.")


if __name__ == "__main__":
    main()
