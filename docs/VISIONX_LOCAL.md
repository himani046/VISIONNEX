# VisionX local prototype

Run `bash scripts/start_visionx.sh` for the locally branded upstream Overseer. Original attribution and license remain intact. Personal non-commercial evaluation only; obtain permission before team/product distribution.

In a second terminal run `bash scripts/start_accident_review.sh` and open http://127.0.0.1:8505. This uses the previously tested local accident environment and checkpoint, not redistributed third-party weights. Override VISIONX_ACCIDENT_PYTHON and VISIONX_ACCIDENT_WEIGHTS if needed. Upload authorized recorded footage. Three consecutive positive frames create a candidate event for human review. This is a separate review page, not yet a native Overseer alert integration.

Existing anomaly dashboard can be tested separately at port 8004. Its false positives are unresolved. Crowd analysis and cross-camera integration remain pending. Do not treat candidate predictions as confirmed incidents. No live dispatch. No third-party checkpoints or private footage are committed.

## Operations panel

Pull main, stop the running app, and run `bash scripts/start_visionx.sh`. Select an authorized camera and open VISIONX ANALYTICS. Observe camera analyzes one available frame using local accident weights; it is not a continuous detector. Observe on a native alert displays its available evidence and report. Download JSON or explicitly create an internal case. The alert distribution uses up to 200 recent native alerts, not all-time totals. Recorded video analysis remains in the lab tab. Runtime/build validation on macOS is pending. General anomaly model and verified cross-camera statistics remain separate/pending.
