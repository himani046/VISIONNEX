#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
git submodule update --init overseer
if ! command -v uv >/dev/null 2>&1; then
    echo "Install uv first: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi
# Local personal-use branding only; preserve upstream license and author credit.
uv run --no-project --python 3.12 python - <<'PY'
from pathlib import Path
for name, old, new in [
    ("overseer/web/src/components/Boot.svelte", '<div class="wordmark">OVERSEER</div>', '<div class="wordmark">VisionX</div>'),
    ("overseer/web/index.html", "<title>Overseer</title>", "<title>VisionX</title>"),
]:
    p = Path(name)
    s = p.read_text(encoding="utf-8-sig")
    if old in s:
        p.write_text(s.replace(old, new), encoding="utf-8")
    elif new not in s:
        raise SystemExit(f"Upstream branding changed: {p}")
PY
uv run --no-project --python 3.12 python - <<'PY'
from pathlib import Path
import shutil
root = Path("overseer")
shutil.copyfile("modules/analytics/VisionXAnalytics.svelte", root/"web/src/components/VisionXAnalytics.svelte")
shutil.copyfile("modules/analytics/visionx_api.py", root/"server/visionx_api.py")
p = root/"web/src/App.svelte"
s = p.read_text(encoding="utf-8-sig")
if "import VisionXAnalytics" not in s:
    s = s.replace("  import Boot from", "  import VisionXAnalytics from './components/VisionXAnalytics.svelte'\n  let visionxOpen = $state(false)\n  import Boot from", 1)
    marker = "<PostFx />"
    assert marker in s
    s = s.replace(marker, """{#if $stage !== 'boot'}
  <button style="position:fixed;right:18px;top:18px;z-index:9000;background:#142b35;color:#b5efff;border:1px solid #5794a4;padding:10px 16px;cursor:pointer" onclick={() => visionxOpen = true}>VISIONX ANALYTICS</button>
{/if}
{#if visionxOpen}<VisionXAnalytics onclose={() => visionxOpen = false}/>{/if}
<PostFx />""", 1)
    p.write_text(s, encoding="utf-8")
p = root/"server/app.py"
s = p.read_text(encoding="utf-8-sig")
if "from .visionx_api import router" not in s:
    marker = 'app = FastAPI(title="OVERSEER Bridge")'
    assert marker in s
    s = s.replace(marker, marker + "\nfrom .visionx_api import router as visionx_router\napp.include_router(visionx_router)", 1)
    p.write_text(s, encoding="utf-8")
PY
uv run --no-project --python 3.12 python - <<'PY'
from pathlib import Path
import shutil
import sqlite3
import os
root = Path("overseer")
shutil.copyfile("modules/analytics/demo_stream.py", root/"server/demo_stream.py")
p = root/"server/app.py"
s = p.read_text(encoding="utf-8-sig")
marker = 'app = FastAPI(title="OVERSEER Bridge")'
if "app.include_router(demo_stream_router)" not in s:
    assert marker in s
    p.write_text(s.replace(marker, marker + "\nfrom .demo_stream import router as demo_stream_router\napp.include_router(demo_stream_router)", 1), encoding="utf-8")
p = root/"web/postcss.config.cjs"
if not p.exists():
    p.write_text("module.exports = { plugins: [] };\n", encoding="utf-8")
video = Path(os.environ.get("VISIONX_DEMO_VIDEO", "Accident-Detector-Python/cr.mp4")).resolve()
if video.is_file():
    p = root/"storage/database.py"
    s = p.read_text(encoding="utf-8-sig")
    s = s.replace('("Dock", "http://eyc.synology.me:10001/mjpg/video.mjpg"', '("Accident Test Zone", "http://127.0.0.1:8787/api/demo/video"')
    p.write_text(s, encoding="utf-8")
    db = root/"data/overseer.db"
    if db.is_file():
        with sqlite3.connect(db) as c:
            backup = db.with_name("overseer.before-demo.db")
            if not backup.exists():
                with sqlite3.connect(backup) as b:
                    c.backup(b)
            c.execute("UPDATE sources SET name=?, url=? WHERE (name=? AND url=?) OR (name=? AND url=?)", ("Accident Test Zone", "http://127.0.0.1:8787/api/demo/video", "Dock", "http://eyc.synology.me:10001/mjpg/video.mjpg", "Accident Test Zone", "http://127.0.0.1:8090/video"))
else:
    print("Optional local demo video missing; existing cameras unchanged.")
PY
# Local assets are not distributed with this repository.
if [ -z "${VISIONX_ACCIDENT_WEIGHTS:-}" ] && [ -f Accident-Detector-Python/best.pt ]; then
    export VISIONX_ACCIDENT_WEIGHTS="$(uv run --no-project --python 3.12 python -c 'from pathlib import Path; print(Path("Accident-Detector-Python/best.pt").resolve())')"
fi
if [ -n "${VISIONX_DEMO_VIDEO:-}" ]; then
    export VISIONX_DEMO_VIDEO="$(uv run --no-project --python 3.12 python -c 'import os; from pathlib import Path; print(Path(os.environ["VISIONX_DEMO_VIDEO"]).resolve())')"
fi
cd overseer
bash overseer.sh
