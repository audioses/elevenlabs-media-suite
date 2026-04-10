"""Guards on music.load_plan — oversized files and non-dict JSON."""

from __future__ import annotations

import json
import os

import pytest

from api import music


def test_load_plan_accepts_valid_dict(tmp_path):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"sections": [], "positive_global_styles": ["jazz"]}))
    data = music.load_plan(str(path))
    assert data["positive_global_styles"] == ["jazz"]


def test_load_plan_rejects_non_dict_toplevel(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(["not", "an", "object"]))
    with pytest.raises(ValueError, match="JSON object"):
        music.load_plan(str(path))


def test_load_plan_rejects_oversized(tmp_path, monkeypatch):
    path = tmp_path / "big.json"
    path.write_bytes(b"a" * 2_000_000)  # 2 MB
    with pytest.raises(ValueError, match="too large"):
        music.load_plan(str(path))
