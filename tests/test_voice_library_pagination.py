"""Public voice-library pagination.

Covers the "can't get more than 30 results" bug: the wrapper used to
request ``page=1`` (skipping the first page) with a fixed page size of 30
and no way to fetch further pages.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from api import voice_library


def _shared_response(voices, has_more, total):
    return SimpleNamespace(voices=voices, has_more=has_more, total_count=total)


@pytest.fixture
def mock_sdk():
    with patch("api.voice_library.SDKWrapper") as wrapper:
        instance = MagicMock()
        sdk = MagicMock()
        instance.sdk = sdk
        wrapper.get_instance.return_value = instance
        yield sdk


# ----------------------------------------------------------------------
# get_shared_voices — page indexing + clamping
# ----------------------------------------------------------------------
def test_default_uses_page_0_and_page_size_100(mock_sdk):
    mock_sdk.voices.get_shared.return_value = _shared_response(
        [{"voice_id": "a", "name": "A"}], False, 1
    )
    out = voice_library.get_shared_voices(api_key="k")
    kwargs = mock_sdk.voices.get_shared.call_args.kwargs
    assert kwargs["page"] == 0  # was 1 — the off-by-one that hid the first page
    assert kwargs["page_size"] == 100  # API maximum (was 30)
    assert out["voices"] == [{"voice_id": "a", "name": "A"}]
    assert out["has_more"] is False
    assert out["total_count"] == 1
    assert out["page"] == 0


def test_page_size_clamped_to_api_max(mock_sdk):
    mock_sdk.voices.get_shared.return_value = _shared_response([], False, 0)
    voice_library.get_shared_voices(api_key="k", page_size=500)
    assert mock_sdk.voices.get_shared.call_args.kwargs["page_size"] == 100


def test_negative_page_clamped_to_zero(mock_sdk):
    mock_sdk.voices.get_shared.return_value = _shared_response([], False, 0)
    voice_library.get_shared_voices(api_key="k", page=-5)
    assert mock_sdk.voices.get_shared.call_args.kwargs["page"] == 0


def test_has_more_surfaced_for_pagination(mock_sdk):
    mock_sdk.voices.get_shared.return_value = _shared_response(
        [{"voice_id": f"v{i}"} for i in range(100)], True, 250
    )
    out = voice_library.get_shared_voices(api_key="k", page=1)
    assert out["has_more"] is True
    assert out["total_count"] == 250
    assert len(out["voices"]) == 100
    assert mock_sdk.voices.get_shared.call_args.kwargs["page"] == 1


# ----------------------------------------------------------------------
# get_all_shared_voices — multi-page accumulation
# ----------------------------------------------------------------------
def test_get_all_accumulates_pages(monkeypatch):
    pages = {
        0: {"voices": [{"voice_id": f"a{i}"} for i in range(100)], "has_more": True, "total_count": 150},
        1: {"voices": [{"voice_id": f"b{i}"} for i in range(50)], "has_more": False, "total_count": 150},
    }
    calls = []

    def fake(*, api_key=None, page=0, page_size=100, **filters):
        calls.append((page, page_size))
        return pages[page]

    monkeypatch.setattr(voice_library, "get_shared_voices", fake)
    out = voice_library.get_all_shared_voices(api_key="k", max_results=200)
    assert out["fetched"] == 150
    assert len(out["voices"]) == 150
    assert out["has_more"] is False
    # Constant page_size, incrementing page number — page math stays correct.
    assert calls == [(0, 100), (1, 100)]


def test_get_all_respects_max_results(monkeypatch):
    # Every page is full and claims has_more -> would loop forever w/o the cap.
    def fake(*, api_key=None, page=0, page_size=100, **filters):
        return {
            "voices": [{"voice_id": f"p{page}_{i}"} for i in range(100)],
            "has_more": True,
            "total_count": 10_000,
        }

    monkeypatch.setattr(voice_library, "get_shared_voices", fake)
    out = voice_library.get_all_shared_voices(api_key="k", max_results=120)
    assert out["fetched"] == 120  # truncated to the cap
    assert len(out["voices"]) == 120
    assert out["has_more"] is True  # signals more remain past the cap


def test_get_all_stops_on_empty_batch(monkeypatch):
    seq = {
        0: {"voices": [{"voice_id": "x"}], "has_more": True, "total_count": 1},
        1: {"voices": [], "has_more": True, "total_count": 1},  # empty -> stop
    }

    def fake(*, api_key=None, page=0, page_size=100, **filters):
        return seq[page]

    monkeypatch.setattr(voice_library, "get_shared_voices", fake)
    out = voice_library.get_all_shared_voices(api_key="k", max_results=200)
    assert out["fetched"] == 1
    assert out["has_more"] is False


def test_get_all_forwards_filters(monkeypatch):
    captured = {}

    def fake(*, api_key=None, page=0, page_size=100, **filters):
        captured.update(filters)
        return {"voices": [], "has_more": False, "total_count": 0}

    monkeypatch.setattr(voice_library, "get_shared_voices", fake)
    voice_library.get_all_shared_voices(api_key="k", search="robot", gender="female")
    assert captured["search"] == "robot"
    assert captured["gender"] == "female"
