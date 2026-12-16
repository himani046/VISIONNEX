"""Looping recorded demo footage, served locally; not a live incident feed."""
import os
import time
from pathlib import Path
import cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

router = APIRouter()
VIDEO = Path(os.environ.get("VISIONX_DEMO_VIDEO", str(Path(__file__).resolve().parents[2] / "Accident-Detector-Python" / "cr.mp4")))

def generate():
    cap = cv2.VideoCapture(str(VIDEO))
    try:
        if not cap.isOpened():
            return
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        while True:
            ok, frame = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
                if not ok:
                    break
            ok, jpeg = cv2.imencode(".jpg", frame)
            if ok:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg.tobytes() + b"\r\n"
            time.sleep(1 / fps)
    finally:
        cap.release()

@router.get("/api/demo/video")
def demo_video():
    if not VIDEO.is_file():
        raise HTTPException(404, "Local demo video missing")
    return StreamingResponse(generate(), media_type="multipart/x-mixed-replace; boundary=frame")
