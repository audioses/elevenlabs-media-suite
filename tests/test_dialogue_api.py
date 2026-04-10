"""Tests for the Text-to-Dialogue wrapper.

Critical: previous implementations mistakenly used
``(text, voice_id)`` kwargs, which silently diverged from the SDK 2.x
signature. This test locks in that we pass ``inputs=[DialogueInput]``.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from api import dialogue, sdk_client


def _install_fake_sdk() -> MagicMock:
    fake_sdk = MagicMock()
    fake_sdk.text_to_dialogue.convert.return_value = iter([b"abc", b"def"])
    wrapper = sdk_client.SDKWrapper.__new__(sdk_client.SDKWrapper)
    wrapper.client = fake_sdk
    wrapper._api_key = "dummy"
    sdk_client.SDKWrapper._instance = wrapper
    return fake_sdk


@pytest.fixture(autouse=True)
def _reset_sdk():
    yield
    sdk_client.SDKWrapper.reset()


def test_generate_dialogue_passes_inputs_list():
    fake_sdk = _install_fake_sdk()

    audio, content_type = dialogue.generate_dialogue(
        [
            {"text": "Hello there.", "voice_id": "voice_a"},
            {"text": "General Kenobi!", "voice_id": "voice_b"},
        ],
        api_key="dummy",
    )

    assert audio == b"abcdef"
    assert content_type == "audio/mpeg"

    call = fake_sdk.text_to_dialogue.convert.call_args
    kwargs = call.kwargs
    assert "inputs" in kwargs
    assert len(kwargs["inputs"]) == 2
    # Each input must carry text + voice_id (either DialogueInput or dict).
    for idx, entry in enumerate(kwargs["inputs"]):
        text = getattr(entry, "text", None) or entry["text"]
        voice_id = getattr(entry, "voice_id", None) or entry["voice_id"]
        assert text
        assert voice_id


def test_missing_text_raises():
    _install_fake_sdk()
    with pytest.raises(ValueError):
        dialogue.generate_dialogue(
            [{"text": "", "voice_id": "v"}],
            api_key="dummy",
        )


def test_missing_voice_raises():
    _install_fake_sdk()
    with pytest.raises(ValueError):
        dialogue.generate_dialogue(
            [{"text": "hi", "voice_id": ""}],
            api_key="dummy",
        )


def test_empty_entries_raises():
    _install_fake_sdk()
    with pytest.raises(ValueError):
        dialogue.generate_dialogue([], api_key="dummy")
