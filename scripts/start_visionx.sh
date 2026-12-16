#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
git submodule update --init overseer
# Local personal-use branding only; preserve upstream license and author credit.
python3 - <<'PY'
from pathlib import Path
for name, old, new in [
    ("overseer/web/src/components/Boot.svelte", '<div class="wordmark">OVERSEER</div>', '<div class="wordmark">VisionX</div>'),
    ("overseer/web/index.html", "<title>Overseer</title>", "<title>VisionX</title>"),
]:
    p = Path(name)
    s = p.read_text()
    if old in s:
        p.write_text(s.replace(old, new))
    elif new not in s:
        raise SystemExit(f"Upstream branding changed: {p}")
PY
cd overseer
bash overseer.sh
