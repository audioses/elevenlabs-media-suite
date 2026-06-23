"""Voice cloning migration: IVC create, background-noise removal, edit guard.

SDK 2.x split ``voices.add`` into ``voices.ivc.create`` / ``voices.pvc.create``
and renamed ``voices.edit`` -> ``voices.update`` (where ``name`` is required).
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from api import voice_cloning


@pytest.fixture
def mock_client():
    client = MagicMock()
    client.api_key = "k"
    return client


@pytest.fixture
def mock_sdk():
    with patch("api.voice_cloning.SDKWrapper") as wrapper:
        instance = MagicMock()
        sdk = MagicMock()
        instance.sdk = sdk
        wrapper.get_instance.return_value = instance
        yield sdk


def _voice(voice_id="v1"):
    v = MagicMock()
    v.voice_id = voice_id
    v.requires_verification = False
    return v


def test_clone_voice_uses_ivc_create(mock_client, mock_sdk, tmp_path):
    sample = tmp_path / "s.wav"
    sample.write_bytes(b"RIFFsample")
    mock_sdk.voices.ivc.create.return_value = _voice("v1")

    out = voice_cloning.clone_voice(mock_client, "Cloned", [str(sample)])

    assert out["voice_id"] == "v1"
    mock_sdk.voices.ivc.create.assert_called_once()
    mock_sdk.voices.add.assert_not_called()


def test_clone_voice_forwards_remove_background_noise(mock_client, mock_sdk, tmp_path):
    sample = tmp_path / "s.wav"
    sample.write_bytes(b"RIFFsample")
    mock_sdk.voices.ivc.create.return_value = _voice("v1")

    voice_cloning.clone_voice(
        mock_client, "Cloned", [str(sample)], remove_background_noise=True
    )
    kwargs = mock_sdk.voices.ivc.create.call_args.kwargs
    assert kwargs["remove_background_noise"] is True


def test_clone_voice_requires_a_sample(mock_client, mock_sdk):
    with pytest.raises(ValueError, match="at least one audio sample"):
        voice_cloning.clone_voice(mock_client, "Cloned", [])


def test_edit_voice_uses_update_and_fetches_missing_name(mock_client, mock_sdk):
    existing = MagicMock()
    existing.name = "Existing Name"
    mock_sdk.voices.get.return_value = existing

    ok = voice_cloning.edit_voice(mock_client, "v1", description="new desc")

    assert ok is True
    mock_sdk.voices.update.assert_called_once()
    args, kwargs = mock_sdk.voices.update.call_args
    assert args[0] == "v1"
    assert kwargs["name"] == "Existing Name"  # fetched since caller passed None
    assert kwargs["description"] == "new desc"


def test_edit_voice_raises_when_name_unavailable(mock_client, mock_sdk):
    no_name = MagicMock()
    no_name.name = None
    mock_sdk.voices.get.return_value = no_name

    with pytest.raises(RuntimeError, match="name is required"):
        voice_cloning.edit_voice(mock_client, "v1", description="x")


def test_delete_voice(mock_client, mock_sdk):
    assert voice_cloning.delete_voice(mock_client, "v1") is True
    mock_sdk.voices.delete.assert_called_with("v1")
