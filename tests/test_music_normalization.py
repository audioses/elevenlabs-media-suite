"""Music composition-plan normalization + model selection.

Covers the broken compose/plan path: UI-built sections omitted the
SDK-required ``negative_local_styles`` and stored ``lines`` as a string,
so the plan failed ``MusicPrompt`` validation and compose broke.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from api import models, music


# ----------------------------------------------------------------------
# Model registry — music_v2 is the new default
# ----------------------------------------------------------------------
def test_music_v2_is_default_and_selectable():
    assert models.LATEST["music"] == "music_v2"
    assert models.CHOICES["music"][0] == "music_v2"
    assert "music_v1" in models.CHOICES["music"]
    assert models.resolve_model("music", None) == "music_v2"
    assert models.resolve_model("music", "latest (recommended)") == "music_v2"
    assert models.resolve_model("music", "music_v1") == "music_v1"


# ----------------------------------------------------------------------
# Section normalization
# ----------------------------------------------------------------------
def test_normalize_section_fills_required_fields():
    raw = {"name": "Verse", "styles": ["rock"], "duration": "5000", "lyrics": "la la\nna na"}
    out = music._normalize_section(raw)
    assert out["section_name"] == "Verse"
    assert out["positive_local_styles"] == ["rock"]
    assert out["negative_local_styles"] == []  # required by SDK, was missing
    assert out["duration_ms"] == 5000  # str -> int
    assert out["lines"] == ["la la", "na na"]  # str -> list[str]


def test_normalize_section_defaults_for_empty():
    out = music._normalize_section({})
    assert out["section_name"] == "section"
    assert out["positive_local_styles"] == []
    assert out["negative_local_styles"] == []
    assert out["duration_ms"] == 0
    assert out["lines"] == []


def test_normalize_section_handles_bad_duration():
    out = music._normalize_section({"duration_ms": "not-a-number"})
    assert out["duration_ms"] == 0


@pytest.mark.skipif(music.MusicPrompt is None, reason="SDK MusicPrompt unavailable")
def test_ui_plan_validates_as_real_musicprompt():
    # The exact shape the section editor used to emit — must now validate
    # against the real SDK SongSection type.
    ui_plan = {
        "positive_global_styles": ["cinematic"],
        "sections": [
            {
                "section_name": "Intro",
                "positive_local_styles": ["ambient"],
                "duration_ms": 8000,
                "lines": "hello world",  # string, not list — used to break
            }
        ],
    }
    plan = music._dict_to_plan(ui_plan)
    assert isinstance(plan, music.MusicPrompt)
    assert plan.sections[0].negative_local_styles == []
    assert plan.sections[0].lines == ["hello world"]


# ----------------------------------------------------------------------
# generate_music wiring
# ----------------------------------------------------------------------
@pytest.fixture
def mock_music_sdk():
    with patch("api.music.SDKWrapper") as wrapper:
        instance = MagicMock()
        sdk = MagicMock()
        instance.sdk = sdk
        sdk.music.compose.return_value = iter([b"au", b"dio"])
        wrapper.get_instance.return_value = instance
        yield sdk


def test_generate_music_with_ui_plan_sends_validated_plan(mock_music_sdk):
    ui_plan = {
        "positive_global_styles": ["jazz"],
        "sections": [{"name": "A", "styles": ["sax"], "duration": 4000, "lyrics": ""}],
    }
    audio = music.generate_music(composition_plan=ui_plan, api_key="k")
    assert audio == b"audio"
    sent = mock_music_sdk.music.compose.call_args.kwargs["composition_plan"]
    if music.MusicPrompt is not None:
        assert isinstance(sent, music.MusicPrompt)
        assert sent.sections[0].negative_local_styles == []
        assert sent.sections[0].lines == []


def test_generate_music_forwards_seed(mock_music_sdk):
    music.generate_music(prompt="hello", seed=42, api_key="k")
    assert mock_music_sdk.music.compose.call_args.kwargs["seed"] == 42


def test_generate_music_omits_seed_when_none(mock_music_sdk):
    music.generate_music(prompt="hello", api_key="k")
    assert "seed" not in mock_music_sdk.music.compose.call_args.kwargs


def test_generate_music_requires_prompt_or_plan():
    with pytest.raises(ValueError, match="prompt or composition_plan"):
        music.generate_music(api_key="k")
