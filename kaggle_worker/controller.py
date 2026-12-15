"""Local Kaggle CLI controller for VISIONNEX batch chunks.

This module is intentionally independent from the FastAPI detector. It stages a
chunk and delegates execution to Kaggle; credentials are read from the normal
Kaggle CLI profile and never from frontend input.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from dotenv import dotenv_values
from typing import Callable


class KaggleWorkerError(RuntimeError):
    pass


class KaggleBatchController:
    def __init__(self, workdir: str | Path | None = None) -> None:
        self.repo_root = Path(__file__).resolve().parents[1]

        # FastAPI's Pydantic Settings reads backend/.env. Load that same file
        # here; real process environment variables always take precedence.
        env_file = self.repo_root / "backend" / ".env"
        file_values = dotenv_values(env_file) if env_file.is_file() else {}

        def config_value(name: str, default: str = "") -> str:
            return (os.getenv(name) or file_values.get(name) or default).strip()

        configured_workdir = workdir or config_value("VISIONNEX_KAGGLE_WORKDIR", "./data/kaggle")
        self.workdir = Path(configured_workdir).expanduser().resolve()
        self.username = config_value("VISIONNEX_KAGGLE_USERNAME")
        self.dataset_slug = config_value("VISIONNEX_KAGGLE_DATASET_SLUG")
        self.kernel_slug = config_value("VISIONNEX_KAGGLE_KERNEL_SLUG")
        self.chunk_size = max(1, int(config_value("VISIONNEX_KAGGLE_BATCH_SIZE", "10")))
        self.accelerator = config_value("VISIONNEX_KAGGLE_ACCELERATOR", "NvidiaTeslaT4")
        self.vehicle_weights = Path(config_value("VISIONNEX_VEHICLE_WEIGHTS", "backend/models/UVH-26-MV-DAMO-YOLO-L.pth"))
        self.people_model = Path(config_value("VISIONNEX_PEOPLE_MODEL", "yolo26x.pt"))
        if not all((self.username, self.dataset_slug, self.kernel_slug)):
            missing = [
                name for name, value in (
                    ("VISIONNEX_KAGGLE_USERNAME", self.username),
                    ("VISIONNEX_KAGGLE_DATASET_SLUG", self.dataset_slug),
                    ("VISIONNEX_KAGGLE_KERNEL_SLUG", self.kernel_slug),
                ) if not value
            ]
            raise KaggleWorkerError(
                f"Missing {', '.join(missing)}. Set them in {env_file} "
                "or in the API process environment, then restart the API."
            )
        if "/" not in self.dataset_slug or "/" not in self.kernel_slug:
            raise KaggleWorkerError("Kaggle dataset and kernel slugs must be username/name.")
        if self.dataset_slug.split("/", 1)[0] != self.username or self.kernel_slug.split("/", 1)[0] != self.username:
            raise KaggleWorkerError("Kaggle slugs must belong to VISIONNEX_KAGGLE_USERNAME.")

    def _cli(self, *args: str, cwd: Path | None = None) -> str:
        try:
            result = subprocess.run(
                ["kaggle", *args], cwd=str(cwd) if cwd else None,
                check=True, capture_output=True, text=True, timeout=60 * 60,
            )
        except FileNotFoundError as exc:
            raise KaggleWorkerError("Kaggle CLI is not installed on the API host.") from exc
        except subprocess.CalledProcessError as exc:
            raise KaggleWorkerError((exc.stderr or exc.stdout or str(exc)).strip()) from exc
        return result.stdout.strip()

    def _stage_chunk(self, batch_id: str, chunk_index: int, videos: list[dict], dataset_slug: str) -> Path:
        stage = self.workdir / batch_id / f"chunk-{chunk_index:04d}"
        if stage.exists():
            shutil.rmtree(stage)
        (stage / "videos").mkdir(parents=True)
        (stage / "models").mkdir()
        manifest = []
        for item in videos:
            source = Path(item["path"]).resolve()
            if not source.is_file():
                raise KaggleWorkerError(f"Video file is missing: {source}")
            suffix = source.suffix.lower()
            relative = Path("videos") / item["video_id"] / f"input{suffix}"
            destination = stage / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            manifest.append({
                "video_id": item["video_id"], "filename": item["filename"],
                "relative_path": relative.as_posix(),
            })
        weights = {
            "UVH-26-MV-DAMO-YOLO-L.pth": self.vehicle_weights,
            "yolo26x.pt": self.people_model,
        }
        for name, path in weights.items():
            source = path if path.is_absolute() else self.repo_root / path
            if not source.is_file():
                raise KaggleWorkerError(f"Required model weights not found: {source}")
            shutil.copy2(source, stage / "models" / name)
        (stage / "manifest.json").write_text(json.dumps({"batch_id": batch_id, "videos": manifest}, indent=2), encoding="utf-8")
        metadata = {
            "title": f"VISIONNEX batch {batch_id[:8]} chunk {chunk_index}",
            "id": dataset_slug,
            "licenses": [{"name": "CC0-1.0"}],
        }
        (stage / "dataset-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return stage

    def submit_chunk(self, batch_id: str, chunk_index: int, videos: list[dict], progress: Callable[[dict], None] | None = None) -> Path:
        # Never reuse a mutable Kaggle dataset/kernel slug between batches.
        # A unique pair prevents a new kernel run from silently consuming an
        # older dataset version or downloading another batch's output.
        batch_token = batch_id.replace("-", "").lower()[:12]
        dataset_name = f"visionnex-input-{batch_token}-c{chunk_index}"
        kernel_name = f"visionnex-worker-{batch_token}-c{chunk_index}"
        dataset_slug = f"{self.username}/{dataset_name}"
        kernel_slug = f"{self.username}/{kernel_name}"

        stage = self._stage_chunk(batch_id, chunk_index, videos, dataset_slug)
        try:
            self._cli("datasets", "create", "-p", str(stage), "--dir-mode", "zip")
        except KaggleWorkerError as exc:
            # A retry of the same batch/chunk may already have created its
            # unique dataset. Version that exact dataset, never the shared one.
            if "already exists" not in str(exc).lower() and "409" not in str(exc):
                raise
            self._cli("datasets", "version", "-p", str(stage), "-m", f"VISIONNEX {batch_id} chunk {chunk_index}", "--dir-mode", "zip")

        source_kernel_dir = self.repo_root / "kaggle_worker" / "kernel"
        kernel_dir = self.workdir / batch_id / f"kernel-{chunk_index:04d}"
        if kernel_dir.exists():
            shutil.rmtree(kernel_dir)
        shutil.copytree(source_kernel_dir, kernel_dir)
        metadata_path = kernel_dir / "kernel-metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["id"] = kernel_slug
        metadata["title"] = f"VISIONNEX {batch_token} chunk {chunk_index}"
        metadata["dataset_sources"] = [dataset_slug]
        metadata["enable_gpu"] = True
        metadata["enable_internet"] = True
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

        push_output = self._cli("kernels", "push", "-p", str(kernel_dir), "--accelerator", self.accelerator)
        print(f"[kaggle] Batch {batch_id} chunk {chunk_index} uses dataset {dataset_slug} and kernel {kernel_slug}", flush=True)
        print(f"[kaggle] Pushed worker kernel {kernel_slug}: {push_output}", flush=True)
        deadline = time.time() + 60 * 60 * 6
        while time.time() < deadline:
            output = self._cli("kernels", "status", kernel_slug)
            lowered = output.lower()
            if progress:
                progress({"batch_id": batch_id, "chunk_index": chunk_index, "kaggle_kernel": kernel_slug, "kaggle_dataset": dataset_slug, "kaggle_status": output})
            if any(word in lowered for word in ("complete", "completed", "success")):
                break
            if any(word in lowered for word in ("error", "failed", "cancel")):
                raise KaggleWorkerError(f"Kaggle kernel {kernel_slug} did not complete: {output}")
            time.sleep(30)
        else:
            raise KaggleWorkerError(f"Timed out waiting for Kaggle kernel {kernel_slug} after six hours.")
        output_dir = self.workdir / batch_id / f"output-{chunk_index:04d}"
        output_dir.mkdir(parents=True, exist_ok=True)
        self._cli("kernels", "output", kernel_slug, "-p", str(output_dir))
        return output_dir

    def run_batch(self, batch_id: str, videos: list[dict], progress: Callable[[dict], None] | None = None) -> list[Path]:
        outputs = []
        chunks = [videos[i:i + self.chunk_size] for i in range(0, len(videos), self.chunk_size)]
        for index, chunk in enumerate(chunks, start=1):
            if progress:
                progress({"batch_id": batch_id, "status": "processing", "chunk_index": index, "total_chunks": len(chunks), "completed_videos": (index - 1) * self.chunk_size, "total_videos": len(videos)})
            outputs.append(self.submit_chunk(batch_id, index, chunk, progress))
        return outputs
