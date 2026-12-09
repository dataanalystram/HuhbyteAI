"""datetime.utcnow() and datetime.utcfromtimestamp() are deprecated since Python 3.12 and scheduled for removal.
App code uses huhqueue.models.utcnow(), which returns the same naive-UTC value the database stores."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_deprecated_utc_datetime_calls():
    hits = [f"{p.relative_to(ROOT)}:{n}" for d in ("huhqueue", "scripts") for p in sorted((ROOT / d).rglob("*.py"))
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if re.search(r"datetime\.(utcnow|utcfromtimestamp)\(", line)]
    assert not hits, f"use huhqueue.models.utcnow() instead: {hits}"
