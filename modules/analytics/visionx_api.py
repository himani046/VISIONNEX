"""Local recorded-video analytics API. Candidate predictions only."""
import os, tempfile, threading, base64
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
import cv2
from ultralytics import YOLO

router = APIRouter(prefix="/api/visionx")
lock = threading.Lock()
models = {}
LIMIT = 100 * 1024 * 1024

def analyze(path, kind, threshold):
    if kind == "accident":
        weights = os.environ.get("VISIONX_ACCIDENT_WEIGHTS", str(Path.home() / "Downloads/Accident-Detector-Python/best.pt"))
        if not Path(weights).is_file():
            raise ValueError("Local accident checkpoint missing")
    else:
        weights = "yolo11n.pt"
    if weights not in models:
        models[weights] = YOLO(weights)
    model = models[weights]
    if kind == "accident" and "accident" not in [str(n).lower() for n in model.names.values()]:
        raise ValueError("Checkpoint lacks accident class")
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = sampled = peak_people = flagged = streak = 0
    peak = 0.0
    events = []
    preview = None
    try:
        if not cap.isOpened():
            raise ValueError("Cannot decode video")
        while frames < 18000:
            ok, frame = cap.read()
            if not ok:
                break
            frames += 1
            if (frames-1) % 3:
                continue
            sampled += 1
            result = model.predict(frame, conf=threshold, device="cpu", verbose=False)[0]
            target = "accident" if kind == "accident" else "person"
            scores = [float(b.conf.item()) for b in result.boxes if str(model.names[int(b.cls.item())]).lower() == target]
            peak_people = max(peak_people, len(scores)) if kind == "crowd" else peak_people
            peak = max(peak, max(scores, default=0))
            positive = bool(scores) if kind == "accident" else len(scores) >= 10
            streak = streak + 1 if positive else 0
            flagged += int(positive)
            if streak == 3:
                events.append({"seconds": round((frames-1)/fps,2) if fps > 0 else None, "confidence": max(scores), "count": len(scores)})
            if preview is None or streak == 3:
                ok, jpg = cv2.imencode(".jpg", result.plot())
                if ok:
                    preview = base64.b64encode(jpg).decode("ascii")
    finally:
        cap.release()
    return dict(kind=kind, frames=frames, sampled=sampled, flagged=flagged, peak=peak, peak_people=peak_people, events=events, preview=preview, truncated=frames>=18000)

@router.post("/analyze/{kind}")
async def upload(kind: str, request: Request, threshold: float = 0.5):
    import asyncio
    if kind not in ("accident", "crowd") or not 0.1 <= threshold <= 0.95:
        raise HTTPException(400, "Invalid module or threshold")
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "Another analysis is running")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "clip.mp4")
            size = 0
            with open(path, "wb") as f:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > LIMIT:
                        raise HTTPException(413, "Maximum upload 100 MB")
                    f.write(chunk)
            try:
                return await asyncio.to_thread(analyze, path, kind, threshold)
            except Exception as exc:
                raise HTTPException(422, str(exc))
    finally:
        lock.release()


# Explicit operator-triggered observation of the currently available camera frame.
# No continuous monitoring or automatic incident confirmation.
@router.post("/observe/{source_id}")
async def observe(source_id: str, threshold: float = 0.5):
    import asyncio
    import numpy as np
    from importlib import import_module
    bridge = import_module('.app', __package__)
    if not 0.1 <= threshold <= 0.95:
        raise HTTPException(400, "Invalid threshold")
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "Another analysis is running")
    try:
        jpeg = await asyncio.to_thread(bridge.backend.stream_frame, source_id) if bridge.backend else None
        if not jpeg:
            raise HTTPException(404, "No current camera frame")
        def infer():
            frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                raise ValueError("Cannot decode current frame")
            weights = os.environ.get("VISIONX_ACCIDENT_WEIGHTS", str(Path.home() / "Downloads/Accident-Detector-Python/best.pt"))
            if not Path(weights).is_file():
                raise ValueError("Local accident checkpoint missing")
            if weights not in models:
                models[weights] = YOLO(weights)
            model = models[weights]
            if "accident" not in [str(n).lower() for n in model.names.values()]:
                raise ValueError("Checkpoint lacks accident class")
            result = model.predict(frame, conf=threshold, device="cpu", verbose=False)[0]
            scores = [float(b.conf.item()) for b in result.boxes if str(model.names[int(b.cls.item())]).lower() == "accident"]
            ok, image = cv2.imencode(".jpg", result.plot())
            import time
            return {"camera": source_id, "timestamp": time.time()*1000, "count": len(scores), "peak": max(scores, default=None), "threshold": threshold, "preview": base64.b64encode(image).decode("ascii") if ok else None, "status": "Candidate — review required" if scores else "No accident prediction in sampled frame"}
        return await asyncio.to_thread(infer)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, str(exc))
    finally:
        lock.release()
