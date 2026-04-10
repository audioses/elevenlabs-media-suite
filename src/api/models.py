"""Canonical latest-model IDs for every feature.

Centralising this lets the UI present a single "Latest (recommended)"
option and the API wrappers pick the right default without each tab
duplicating the literal. Update this file when ElevenLabs ships a new
flagship model.

Source: https://elevenlabs.io/docs/overview/models (April 2026).
"""

from __future__ import annotations

import typing

# Mapping of feature key → latest recommended model ID.
LATEST: typing.Dict[str, str] = {
    "tts": "eleven_v3",
    "dialogue": "eleven_v3",
    "music": "music_v1",
    "sfx": "eleven_text_to_sound_v2",
    "stt": "scribe_v2",
    "stt_realtime": "scribe_v2_realtime",
    "sts": "eleven_multilingual_sts_v2",
    "ttv": "eleven_ttv_v3",
}


# All supported IDs per feature, in descending recommendation order.
CHOICES: typing.Dict[str, typing.List[str]] = {
    "tts": [
        "eleven_v3",
        "eleven_multilingual_v2",
        "eleven_turbo_v2_5",
        "eleven_flash_v2_5",
    ],
    "dialogue": [
        "eleven_v3",
    ],
    "music": [
        "music_v1",
    ],
    "sfx": [
        "eleven_text_to_sound_v2",
    ],
    "stt": [
        "scribe_v2",
        "scribe_v2_realtime",
    ],
    "sts": [
        "eleven_multilingual_sts_v2",
        "eleven_english_sts_v2",
    ],
    "ttv": [
        "eleven_ttv_v3",
        "eleven_multilingual_ttv_v2",
    ],
}


_LATEST_LABEL = "latest (recommended)"


def selector_choices(feature: str) -> typing.List[str]:
    """Return UI combobox items with the recommended label first."""
    ids = CHOICES.get(feature, [])
    return [_LATEST_LABEL, *ids]


def resolve_model(feature: str, selected: typing.Optional[str]) -> str:
    """Resolve a user selection to a concrete model ID.

    ``None`` or the recommended label both map to the latest ID.
    """
    if not selected or _LATEST_LABEL in selected.lower():
        return LATEST.get(feature, "")
    return selected
