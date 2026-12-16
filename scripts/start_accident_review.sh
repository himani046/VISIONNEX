#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${VISIONX_ACCIDENT_PYTHON:-$HOME/Downloads/Accident-Detector-Python/.venv/bin/python}"
if [ ! -x "$PY" ]; then
  echo "Set VISIONX_ACCIDENT_PYTHON to the tested accident environment's Python executable."
  exit 1
fi
"$PY" -m pip --version >/dev/null 2>&1 || true
uv pip install --python "$PY" streamlit
exec "$PY" -m streamlit run modules/accident_detection/app.py --server.address 127.0.0.1 --server.port 8505
