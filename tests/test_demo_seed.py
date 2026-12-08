"""scripts/demo_seed.py fills a data dir for screenshots, e2e runs and first-time users trying the UI.

On main it stopped at the first YouTube post (PostError 422 title_required), leaving a half-seeded dir."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="the seed renders short demo clips with ffmpeg")
def test_demo_seed_runs_to_the_end(tmp_path):
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    env.update(HUHQ_DATA_DIR=str(tmp_path / "demo"), HUHQ_ENABLE_FAKE="1")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_seed.py")], env=env, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "seeded" in r.stdout
    # a second run is a no-op, not a crash
    r2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_seed.py")], env=env, capture_output=True, text=True, timeout=60)
    assert r2.returncode == 0 and "already seeded" in r2.stdout
