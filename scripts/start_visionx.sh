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
python3 - <<'PY'
from pathlib import Path
import shutil
root = Path("overseer")
shutil.copyfile("modules/analytics/VisionXAnalytics.svelte", root/"web/src/components/VisionXAnalytics.svelte")
shutil.copyfile("modules/analytics/visionx_api.py", root/"server/visionx_api.py")
p = root/"web/src/App.svelte"
s = p.read_text()
if "import VisionXAnalytics" not in s:
    s = s.replace("  import Boot from", "  import VisionXAnalytics from './components/VisionXAnalytics.svelte'\n  let visionxOpen = $state(false)\n  import Boot from", 1)
    marker = "<PostFx />"
    assert marker in s
    s = s.replace(marker, """{#if $stage !== 'boot'}
  <button style="position:fixed;right:18px;top:18px;z-index:9000;background:#142b35;color:#b5efff;border:1px solid #5794a4;padding:10px 16px;cursor:pointer" onclick={() => visionxOpen = true}>VISIONX ANALYTICS</button>
{/if}
{#if visionxOpen}<VisionXAnalytics onclose={() => visionxOpen = false}/>{/if}
<PostFx />""", 1)
    p.write_text(s)
p = root/"server/app.py"
s = p.read_text()
if "from .visionx_api import router" not in s:
    marker = 'app = FastAPI(title="OVERSEER Bridge")'
    assert marker in s
    s = s.replace(marker, marker + "\nfrom .visionx_api import router as visionx_router\napp.include_router(visionx_router)", 1)
    p.write_text(s)
PY
cd overseer
bash overseer.sh
