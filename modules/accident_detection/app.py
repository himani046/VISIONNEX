"""Local VisionX accident review; use only authorized footage and trusted weights."""
import os
import tempfile
from pathlib import Path
import cv2
import streamlit as st
from ultralytics import YOLO

st.set_page_config(page_title="VisionX Accident Review", layout="wide")
st.title("VisionX | Accident review")
st.caption("Candidate detections require human confirmation.")
st.markdown("[Open VisionX surveillance dashboard](http://127.0.0.1:8787)")
weights = Path(os.environ.get("VISIONX_ACCIDENT_WEIGHTS", str(Path.home() / "Downloads/Accident-Detector-Python/best.pt")))
if not weights.is_file():
    st.error(f"Trusted local checkpoint not found: {weights}")
    st.stop()

@st.cache_resource
def load_model(path):
    return YOLO(path)

video = st.file_uploader("Authorized CCTV clip", type=["mp4", "avi", "mov"])
confidence = st.slider("Detection confidence", 0.1, 0.95, 0.5)
if video and st.button("Analyze"):
    model = load_model(str(weights))
    names = model.names
    if not any(str(n).strip().lower() == "accident" for n in names.values()):
        st.error("Checkpoint does not contain the accident class.")
        st.stop()
    preview = st.empty()
    status = st.empty()
    events = []
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / ("input" + Path(video.name).suffix)
        source.write_bytes(video.getvalue())
        cap = cv2.VideoCapture(str(source))
        fps = cap.get(cv2.CAP_PROP_FPS)
        frame_no = 0
        streak = 0
        try:
            if not cap.isOpened():
                st.error("Cannot decode video.")
                st.stop()
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                frame_no += 1
                result = model.predict(frame, conf=confidence, device="cpu", verbose=False)[0]
                scores = [float(b.conf.item()) for b in result.boxes if str(names[int(b.cls.item())]).strip().lower() == "accident"]
                streak = streak + 1 if scores else 0
                if streak == 3:
                    events.append({"frame": frame_no, "seconds": round((frame_no-1)/fps, 2) if fps > 0 else None, "confidence": round(max(scores), 3), "status": "Review required"})
                if frame_no % 3 == 0:
                    preview.image(result.plot(), channels="BGR")
                    status.write(f"Processed {frame_no} frames | {len(events)} candidate events")
        finally:
            cap.release()
    st.write(f"Processed {frame_no} frames")
    st.dataframe(events)
    if not events:
        st.info("No sustained accident predictions at this threshold.")
