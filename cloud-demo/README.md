---
title: VisionX Cloud Demo
sdk: docker
app_port: 7860
---

# VisionX Cloud Demo

Independent synthetic interface and fictional incident report workflow. No Overseer code, third-party model weights, real CCTV or accident footage. No AI inference or persistent incident storage. Do not use for real surveillance.

Deploy only the contents of this directory to a Hugging Face Docker Space, not the parent repository or submodule. Choose CPU Basic if offered. Free hosting availability and limits may change.

Local test: `docker build -t visionx-cloud .` then `docker run --rm -p 7860:7860 visionx-cloud`. Open http://localhost:7860 and check /health.

The full local application is separate and requires upstream permissions before hosted distribution.
