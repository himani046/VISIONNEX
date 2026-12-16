"""Independent synthetic demonstration. No upstream code, footage or models."""
import asyncio
import io
import math
import time
from PIL import Image, ImageDraw
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse

app = FastAPI(title="VisionX Cloud Demo")

def frame(t):
    im = Image.new("RGB", (640, 360), "#17252c")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 100, 640, 300), fill="#414b55")
    for x in range(0, 640, 80):
        d.rectangle((x, 197, x+40, 202), fill="#ddddbb")
    x = int((t % 12) / 12 * 560)
    d.rounded_rectangle((x, 125, x+70, 170), radius=8, fill="#4ab5e8")
    d.rounded_rectangle((560-x, 230, 630-x, 275), radius=8, fill="#eab45a")
    d.text((16, 16), "VISIONX / SYNTHETIC CAMERA", fill="white")
    d.text((16, 325), "SIMULATION ONLY - NO LIVE CCTV OR AI INFERENCE", fill="white")
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()

@app.get("/stream")
async def stream():
    async def generate():
        while True:
            jpg = frame(time.monotonic())
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            await asyncio.sleep(0.15)
    return StreamingResponse(generate(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/health")
def health():
    return {"status":"ok","mode":"synthetic","ai_inference":False}

@app.get("/", response_class=HTMLResponse)
def home():
    return """<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><title>VisionX Cloud Demo</title><style>
    *{box-sizing:border-box}body{background:#0b151e;color:#e1edf4;font:16px system-ui;margin:0}main{max-width:1000px;margin:auto;padding:32px 20px}header{border-bottom:1px solid #304554;padding-bottom:20px}h1{letter-spacing:3px;color:#79d7ed}section{background:#142430;border:1px solid #304554;border-radius:12px;padding:20px;margin:20px 0}img{width:100%;border-radius:8px}button{background:#79d7ed;color:#10212b;border:0;border-radius:6px;padding:12px;cursor:pointer}small{color:#aac0cc}pre{white-space:pre-wrap}
    </style></head><body><main><header><h1>VISIONX</h1><p>Cloud demonstration / synthetic surveillance interface</p><small>Independent prototype. No live CCTV, trained models or real incident detection.</small></header><section><h2>Camera 01 / Simulated road</h2><img src="/stream" alt="Animated synthetic road with two vehicles"></section><section><h2>Incident review workflow</h2><p>Generate a fictional report to demonstrate the operator workflow.</p><button onclick="report()">Generate sample report</button> <button onclick="download()">Download JSON</button><pre id="result">No sample report generated.</pre></section></main><script>
    let sample=null;function report(){sample={mode:"synthetic",camera:"Demo 01",timestamp:new Date().toISOString(),type:"Fictional accident review",status:"Example only",confidence:null};document.getElementById("result").textContent=JSON.stringify(sample,null,2)}function download(){if(!sample)report();const u=URL.createObjectURL(new Blob([JSON.stringify(sample,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=u;a.download="visionx-sample.json";a.click();URL.revokeObjectURL(u)}
    </script></body></html>"""
