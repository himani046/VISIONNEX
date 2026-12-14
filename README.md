# VISIONNEX Command Interface

Daylight cartographic traffic telemetry frontend built with React, Vite, Tailwind CSS, Framer Motion and Leaflet.

## Run locally

    npm install
    npm run dev

## Production build

    npm run build
    npm run preview

## Current status

This is a frontend prototype with simulated telemetry. It does not connect to a real CCTV or RTSP source, FastAPI backend, YOLO inference process, ByteTrack service, OCR engine, PostgreSQL/PostGIS, FAISS or pgvector yet.

Camera coordinates, vehicle IDs, license plates, confidence values, events and similarity scores are illustrative demo data. Do not use them as real surveillance or incident evidence.

## Included

- Daylight cartographic palette and tabular telemetry typography
- Canvas vehicle viewport with YOLO-style boxes and trajectory tails
- Selectable object inspector
- Leaflet camera registry and geofence
- Detection, geofence and Re-ID tabs
- Simulated event and ANPR telemetry
- Timeline scrubber and playback controls
- Command palette: Cmd+K / Ctrl+K
- Keyboard toggles: B for boxes, T for trails, Esc to close overlays

## Integration sequence

1. Replace simulated telemetry with a FastAPI WebSocket event contract.
2. Connect authorized video sources and decoded frames.
3. Connect camera registry and geofences to PostgreSQL/PostGIS.
4. Connect real detections, track IDs and OCR results.
5. Connect cross-camera embeddings and FAISS/pgvector similarity search.
6. Add authentication, audit logging and evidence-retention controls.

Use only CCTV feeds and datasets for which the project has authorization. Default camera coordinates are illustrative Indore demo locations.