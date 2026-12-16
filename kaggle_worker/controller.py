"""Local Kaggle CLI controller for VISIONNEX batch chunks.

This module is intentionally independent from the FastAPI detector. It stages a
chunk and delegates execution to Kaggle; credentials are read from the normal
Kaggle CLI profile and never from frontend input.
"""
from __future__ import annotations

import json
import hashlib
import os
import shutil
import subprocess
import time
import uuid
import contextlib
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

    @contextlib.contextmanager
    def _submission_lock(self):
        """Serialize use of the shared Kaggle dataset and kernel across API processes."""
        self.workdir.mkdir(parents=True, exist_ok=True)
        lock_path = self.workdir / ".kaggle-submission.lock"
        with lock_path.open("a+b") as lock_file:
            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"0")
                lock_file.flush()
            lock_file.seek(0)
            if os.name == "nt":
                import msvcrt
                while True:
                    try:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
                        break
                    except OSError:
                        time.sleep(1)
                try:
                    yield
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def _stage_chunk(self, batch_id: str, chunk_index: int, videos: list[dict]) -> Path:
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
        manifest_path = stage / "manifest.json"
        manifest_payload = {"batch_id": batch_id, "videos": manifest}
        manifest_path.write_text(json.dumps(manifest_payload, indent=2), encoding="utf-8")

        # Read back the exact file that will be uploaded; fail locally if staging
        # accidentally contains another batch or a missing/misnamed video.
        staged = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = {item["video_id"]: item["filename"] for item in videos}
        actual = {
            item.get("video_id"): item.get("filename")
            for item in staged.get("videos", [])
        }
        if staged.get("batch_id") != batch_id or actual != expected:
            raise KaggleWorkerError(
                f"Staged manifest identity mismatch: expected batch={batch_id}, "
                f"videos={expected}; found batch={staged.get('batch_id')}, videos={actual}."
            )
        for item in staged["videos"]:
            video_path = stage / item["relative_path"]
            if not video_path.is_file():
                raise KaggleWorkerError(
                    f"Staged manifest references a missing video: {item['relative_path']}"
                )
            print(
                f"[stage] batch={batch_id} video_id={item['video_id']} "
                f"filename={item['filename']!r} bytes={video_path.stat().st_size}",
                flush=True,
            )
        print(f"[stage] Verified manifest: {manifest_path}", flush=True)

        metadata = {
            "title": f"VISIONNEX batch {batch_id[:8]} chunk {chunk_index}",
            "id": self.dataset_slug,
            "licenses": [{"name": "CC0-1.0"}],
        }
        (stage / "dataset-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return stage

    def submit_chunk(self, batch_id: str, chunk_index: int, videos: list[dict], progress: Callable[[dict], None] | None = None) -> Path:
        # Dataset and kernel slugs are shared by every batch. Hold a cross-process
        # lock from staging through output download so concurrent requests cannot
        # overwrite the dataset or replace the running kernel mid-execution.
        with self._submission_lock():
            print(
                f"[kaggle] Acquired shared dataset/kernel lock for batch={batch_id} "
                f"chunk={chunk_index}",
                flush=True,
            )
            return self._submit_chunk_locked(batch_id, chunk_index, videos, progress)

    def _download_validated_output(
        self, batch_id: str, chunk_index: int, videos: list[dict], output_dir: Path,
        attempts: int = 8, retry_delay: int = 20,
    ) -> Path:
        """Retry Kaggle artifact publication until this exact chunk is downloadable.

        Kaggle can report a terminal kernel state before its output artifacts are
        immediately available through the CLI. Each attempt starts with a clean
        destination so stale files can never satisfy validation.
        """
        expected_ids = {item["video_id"] for item in videos}
        last_problem = "Kaggle output has not been published yet."
        for attempt in range(1, attempts + 1):
            if output_dir.exists():
                shutil.rmtree(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            try:
                cli_output = self._cli(
                    "kernels", "output", self.kernel_slug, "-p", str(output_dir)
                )
                results_dir = output_dir / "results"
                required = [
                    results_dir / "batch_status.json",
                    results_dir / "video_status.jsonl",
                    results_dir / "detections.jsonl",
                ]
                missing = [str(path) for path in required if not path.is_file()]
                if missing:
                    last_problem = f"Downloaded output is missing required files: {missing}. CLI: {cli_output}"
                else:
                    batch_status = json.loads(required[0].read_text(encoding="utf-8"))
                    if batch_status.get("batch_id") != batch_id:
                        last_problem = (
                            "Downloaded output belongs to a different batch: "
                            f"expected={batch_id}, received={batch_status.get('batch_id')!r}."
                        )
                    elif int(batch_status.get("total_videos", -1)) != len(expected_ids):
                        last_problem = (
                            "Downloaded output has the wrong video count: "
                            f"expected={len(expected_ids)}, received={batch_status.get('total_videos')!r}."
                        )
                    else:
                        returned_ids = set()
                        video_rows = {}
                        for line in required[1].read_text(encoding="utf-8").splitlines():
                            if line.strip():
                                row = json.loads(line)
                                video_id = row.get("video_id")
                                if video_id in returned_ids:
                                    raise ValueError(f"Duplicate video status for {video_id}.")
                                returned_ids.add(video_id)
                                video_rows[video_id] = row
                                if row.get("status") not in {"completed", "failed"}:
                                    raise ValueError(
                                        f"Video {video_id} has non-terminal status {row.get('status')!r}."
                                    )
                        if returned_ids != expected_ids:
                            last_problem = (
                                "Downloaded output video IDs do not match this chunk: "
                                f"missing={sorted(expected_ids - returned_ids)}, "
                                f"unexpected={sorted(returned_ids - expected_ids)}."
                            )
                        else:
                            completed_ids = sorted(
                                video_id for video_id, row in video_rows.items()
                                if row.get("status") == "completed"
                            )
                            failed_rows = [
                                {
                                    "video_id": video_id,
                                    "filename": video_rows[video_id].get("filename"),
                                    "error": video_rows[video_id].get("error"),
                                }
                                for video_id in sorted(expected_ids)
                                if video_rows[video_id].get("status") == "failed"
                            ]
                            expected_completed = len(expected_ids)
                            reported_completed = int(batch_status.get("completed_videos", -1))
                            reported_failed = int(batch_status.get("failed_videos", -1))
                            if failed_rows or reported_failed != 0 or reported_completed != expected_completed or batch_status.get("status") != "completed" or len(completed_ids) != expected_completed:
                                raise KaggleWorkerError(
                                    f"Kaggle kernel execution finished, but video batch did not "
                                    f"complete successfully: batch={batch_id}, "
                                    f"batch_status={batch_status}, completed_video_ids={completed_ids}, "
                                    f"failed_videos={failed_rows}."
                                )
                            print(
                                f"[kaggle-output] VIDEO BATCH COMPLETED: batch={batch_id} "
                                f"chunk={chunk_index} completed={len(completed_ids)}/{len(expected_ids)} "
                                f"failed=0 attempt={attempt}/{attempts}.",
                                flush=True,
                            )
                            return output_dir
            except (KaggleWorkerError, OSError, ValueError, json.JSONDecodeError) as exc:
                last_problem = str(exc)
            print(
                f"[kaggle-output] Artifacts not ready for batch={batch_id} "
                f"chunk={chunk_index} attempt={attempt}/{attempts}: {last_problem}",
                flush=True,
            )
            if attempt < attempts:
                time.sleep(retry_delay)
        raise KaggleWorkerError(
            f"Kaggle kernel reached a terminal state, but matching output for "
            f"batch={batch_id} chunk={chunk_index} was not downloadable after "
            f"{attempts} attempts: {last_problem}"
        )

    def _dataset_version_state(self) -> tuple[str, int]:
        """Return Kaggle dataset processing state and published version number."""
        output = self._cli(
            "datasets", "status", self.dataset_slug,
            "--format", "json(status,current_version_number)",
        )
        try:
            payload = json.loads(output)
        except json.JSONDecodeError as exc:
            raise KaggleWorkerError(f"Kaggle dataset status did not return valid JSON: {output!r}") from exc
        status = str(payload.get("status", "")).upper()
        version = payload.get("current_version_number", payload.get("currentVersionNumber"))
        try:
            version_number = int(version)
        except (TypeError, ValueError) as exc:
            raise KaggleWorkerError(f"Kaggle dataset status omitted current_version_number: {payload!r}") from exc
        return status, version_number

    def _wait_for_dataset_version(self, previous_version: int, batch_id: str) -> int:
        """Do not push the kernel until Kaggle has processed the newly uploaded version."""
        deadline = time.time() + 20 * 60
        last_state = "not checked"
        while time.time() < deadline:
            status, version = self._dataset_version_state()
            last_state = f"status={status}, current_version_number={version}"
            print(f"[kaggle-dataset] Waiting for fresh version for batch={batch_id}: {last_state}; previous={previous_version}", flush=True)
            if status in {"READY", "COMPLETE", "COMPLETED"} and version > previous_version:
                return version
            if status in {"ERROR", "PROCESSING_ERROR", "DELETED"}:
                raise KaggleWorkerError(f"Kaggle rejected dataset publication for batch={batch_id}: {last_state}")
            time.sleep(15)
        raise KaggleWorkerError(f"Timed out waiting for Kaggle to publish a new dataset version for batch={batch_id}. Previous version={previous_version}; last state={last_state}.")
    @staticmethod
    def _parse_kernel_status(output: str) -> str:
        """Normalize Kaggle CLI status output across plain-text and JSON formats."""
        raw = output.strip()
        if not raw:
            return ""
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            for key in ("status", "kernel_status", "state"):
                value = payload.get(key)
                if value is not None:
                    return str(value).strip().strip("\"'").upper()
        token = raw.splitlines()[-1].strip().rstrip(".,; ").strip("\"'")
        if "." in token:
            token = token.rsplit(".", 1)[-1]
        return token.strip().strip("\"'").upper()

    def _submit_chunk_locked(self, batch_id: str, chunk_index: int, videos: list[dict], progress: Callable[[dict], None] | None = None) -> Path:
        stage = self._stage_chunk(batch_id, chunk_index, videos)
        # The dataset slug is intentionally shared, but its CONTENTS must be
        # versioned for every chunk. Do not call `datasets create` here:
        # Kaggle may report a successful create/update without publishing the
        # newly staged files as the active version, leaving the kernel mounted
        # against the previous manifest. Always publish an explicit new version
        # before pushing the kernel.
        manifest_path = stage / "manifest.json"
        staged_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if staged_manifest.get("batch_id") != batch_id:
            raise KaggleWorkerError(
                f"Refusing to publish dataset: staged batch ID "
                f"{staged_manifest.get('batch_id')!r} does not match {batch_id!r}."
            )
        _, previous_version = self._dataset_version_state()
        try:
            version_output = self._cli(
                "datasets", "version", "-p", str(stage),
                "-m", f"VISIONNEX batch {batch_id} chunk {chunk_index}",
                "--dir-mode", "zip",
            )
        except KaggleWorkerError as version_error:
            raise KaggleWorkerError(
                f"Failed to publish a fresh Kaggle dataset version for "
                f"batch={batch_id} chunk={chunk_index}: {version_error}"
            ) from version_error
        print(
            f"[kaggle-dataset] Published a NEW dataset version for "
            f"batch={batch_id} chunk={chunk_index}; manifest videos="
            f"{len(staged_manifest.get('videos', []))}: {version_output}",
            flush=True,
        )
        published_version = self._wait_for_dataset_version(previous_version, batch_id)
        print(f"[kaggle-dataset] Confirmed READY version={published_version} for batch={batch_id} chunk={chunk_index}.", flush=True)
        source_kernel_dir = self.repo_root / "kaggle_worker" / "kernel"
        # Kaggle script kernels upload the declared code_file; arbitrary
        # neighboring files are not guaranteed to be present in /kaggle/src.
        # Build an isolated submission directory and embed this chunk's
        # expected identity directly into the uploaded worker.py source.
        kernel_dir = self.workdir / batch_id / f"kernel-{chunk_index:04d}"
        if kernel_dir.exists():
            shutil.rmtree(kernel_dir)
        shutil.copytree(source_kernel_dir, kernel_dir)
        worker_path = kernel_dir / "worker.py"
        worker_source = worker_path.read_text(encoding="utf-8")
        expected_literal = json.dumps({
            "batch_id": batch_id,
            "chunk_index": chunk_index,
            "video_ids": sorted(item["video_id"] for item in videos),
        }, sort_keys=True)
        placeholder = "EXPECTED_BATCH = None  # replaced by controller before Kaggle push"
        if worker_source.count(placeholder) != 1:
            raise KaggleWorkerError(
                "Kaggle worker template must contain exactly one EXPECTED_BATCH placeholder."
            )
        submitted_worker = worker_source.replace(
            placeholder,
            f"EXPECTED_BATCH = json.loads({json.dumps(expected_literal)})",
        )
        if "expected_batch.json" in submitted_worker or placeholder in submitted_worker:
            raise KaggleWorkerError(
                "Refusing to push stale worker source: expected batch identity "
                "must be embedded directly in worker.py."
            )
        expected_assignment = f"EXPECTED_BATCH = json.loads({json.dumps(expected_literal)})"
        if submitted_worker.count(expected_assignment) != 1:
            raise KaggleWorkerError(
                "Generated Kaggle worker does not contain exactly one embedded "
                "expected-batch identity."
            )
        worker_path.write_text(submitted_worker, encoding="utf-8")
        worker_sha256 = hashlib.sha256(worker_path.read_bytes()).hexdigest()
        metadata_path = kernel_dir / "kernel-metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["id"] = self.kernel_slug
        metadata["title"] = "VISIONNEX Batch Worker"
        metadata["code_file"] = "worker.py"
        metadata["dataset_sources"] = [self.dataset_slug]
        metadata["enable_gpu"] = True
        metadata["enable_internet"] = True
        if metadata.get("code_file") != "worker.py" or metadata.get("dataset_sources") != [self.dataset_slug]:
            raise KaggleWorkerError(
                "Refusing to push Kaggle kernel: code_file or dataset_sources "
                "does not match the validated batch submission."
            )
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print(
            f"[kaggle-kernel] Verified submission source=worker.py sha256={worker_sha256} "
            f"batch={batch_id} chunk={chunk_index} videos={len(videos)} "
            f"dataset={self.dataset_slug} version={published_version}",
            flush=True,
        )
        push_output = self._cli("kernels", "push", "-p", str(kernel_dir), "--accelerator", self.accelerator)
        print(f"[kaggle] Pushed worker kernel {self.kernel_slug}: {push_output}", flush=True)
        # A shared kernel slug can briefly report the PREVIOUS run's terminal
        # state immediately after push. Do not mistake that stale status for this
        # batch. First require evidence that the newly pushed run has started.
        launch_deadline = time.time() + 15 * 60
        run_started = False
        terminal_output = None
        while time.time() < launch_deadline:
            output = self._cli("kernels", "status", self.kernel_slug)
            status_token = self._parse_kernel_status(output)
            if progress:
                progress({
                    "batch_id": batch_id, "chunk_index": chunk_index,
                    "kaggle_status": output, "waiting_for_new_run_start": not run_started,
                })
            if status_token in {"QUEUED", "PENDING", "STARTING", "INITIALIZED", "RUNNING"}:
                run_started = True
                print(
                    f"[kaggle] New execution observed for batch={batch_id}: {status_token}",
                    flush=True,
                )
                break
            # A terminal ERROR after this push is a real execution failure;
            # do not wait 15 minutes or misclassify it as the previous run.
            if status_token in {"ERROR", "FAILED", "FAILURE"}:
                raise KaggleWorkerError(
                    f"New Kaggle execution entered {status_token} before startup "
                    f"could be confirmed for batch={batch_id}: {output}"
                )
            # Other terminal states before observing startup may belong to the
            # previous execution. Keep polling; never download its artifacts.
            print(
                f"[kaggle] Waiting for new execution to start; current status="
                f"{status_token or output!r} batch={batch_id}",
                flush=True,
            )
            time.sleep(15)
        if not run_started:
            raise KaggleWorkerError(
                f"Kaggle did not expose a new queued/running execution within 15 minutes "
                f"after pushing batch={batch_id}. Refusing to download potentially stale "
                "output from the shared kernel slug."
            )

        deadline = time.time() + 60 * 60 * 6
        while time.time() < deadline:
            output = self._cli("kernels", "status", self.kernel_slug)
            status_token = self._parse_kernel_status(output)
            if progress:
                progress({"batch_id": batch_id, "chunk_index": chunk_index, "kaggle_status": output})
            if status_token in {"COMPLETE", "COMPLETED", "SUCCESS", "SUCCEEDED"}:
                terminal_output = output
                break
            if "CANCEL" in status_token:
                print(
                    f"[kaggle] Kernel reports cancellation for active batch={batch_id}; "
                    "checking whether complete, matching output is available.",
                    flush=True,
                )
                terminal_output = output
                break
            if status_token in {"ERROR", "FAILED", "FAILURE"}:
                raise KaggleWorkerError(f"Kaggle kernel did not complete: {output}")
            time.sleep(30)
        else:
            raise KaggleWorkerError("Timed out waiting for Kaggle kernel after six hours.")
        output_dir = self.workdir / batch_id / f"output-{chunk_index:04d}"
        return self._download_validated_output(batch_id, chunk_index, videos, output_dir)

    def run_batch(self, batch_id: str, videos: list[dict], progress: Callable[[dict], None] | None = None) -> list[Path]:
        outputs = []
        chunks = [videos[i:i + self.chunk_size] for i in range(0, len(videos), self.chunk_size)]
        for index, chunk in enumerate(chunks, start=1):
            if progress:
                progress({"batch_id": batch_id, "status": "processing", "chunk_index": index, "total_chunks": len(chunks), "completed_videos": (index - 1) * self.chunk_size, "total_videos": len(videos)})
            outputs.append(self.submit_chunk(batch_id, index, chunk, progress))
        return outputs
