"""Tests for latest-model resolver."""

from api.models import CHOICES, LATEST, resolve_model, selector_choices


def test_latest_has_all_features():
    for feature in ("tts", "dialogue", "music", "sfx", "stt"):
        assert feature in LATEST
        assert LATEST[feature]


def test_selector_starts_with_latest_label():
    choices = selector_choices("tts")
    assert choices[0] == "latest (recommended)"
    # Model IDs follow.
    for model_id in CHOICES["tts"]:
        assert model_id in choices


def test_resolve_none_returns_latest():
    assert resolve_model("tts", None) == LATEST["tts"]


def test_resolve_latest_label_returns_latest():
    assert resolve_model("music", "latest (recommended)") == LATEST["music"]
    assert resolve_model("music", "Latest (recommended)") == LATEST["music"]


def test_resolve_specific_id_passthrough():
    assert resolve_model("tts", "eleven_turbo_v2_5") == "eleven_turbo_v2_5"
