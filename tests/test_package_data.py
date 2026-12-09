"""Every file under huhqueue/static must be in [tool.setuptools.package-data], or `pip install .` (and so the Docker
image) ships without it."""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_every_static_file_is_package_data():
    tomllib = pytest.importorskip("tomllib")   # Python 3.11+
    pkg = ROOT / "huhqueue"
    globs = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]["package-data"]["huhqueue"]
    shipped = {p for g in globs for p in pkg.glob(g) if p.is_file()}
    missing = sorted(p.relative_to(pkg).as_posix() for p in (pkg / "static").rglob("*") if p.is_file() and p not in shipped)
    assert not missing, f"not in [tool.setuptools.package-data]: {missing}"
