"""ElevenLabs Instant Voice Cloning (IVC) wrapper."""

from __future__ import annotations

import logging
import os
import typing

from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.voice_cloning")


def clone_voice(
    client: typing.Any,
    name: str,
    audio_files: typing.List[str],
    description: typing.Optional[str] = None,
    labels: typing.Optional[typing.Dict[str, str]] = None,
    remove_background_noise: typing.Optional[bool] = None,
) -> typing.Dict[str, typing.Any]:
    """Clone a voice from one or more audio samples (Instant Voice Cloning).

    Args:
        client: Legacy client (used to obtain the API key).
        name: Name of the new voice.
        audio_files: List of file paths to upload as samples.
        description: Optional description for the voice.
        labels: Optional metadata labels (dict[str, str]).
        remove_background_noise: Strip background noise from the samples
            before cloning (SDK 2.x IVC feature).

    Returns:
        Dict with ``voice_id`` and ``name`` of the created voice.
    """
    if not name:
        raise ValueError("name is required")
    if not audio_files:
        raise ValueError("at least one audio sample is required")

    for path in audio_files:
        if not os.path.exists(path):
            raise FileNotFoundError(path)

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    handles: typing.List[typing.IO[bytes]] = []
    try:
        for path in audio_files:
            handles.append(open(path, "rb"))

        kwargs: typing.Dict[str, typing.Any] = {
            "name": name,
            "files": handles,
        }
        if description:
            kwargs["description"] = description
        if labels:
            kwargs["labels"] = labels
        if remove_background_noise is not None:
            kwargs["remove_background_noise"] = bool(remove_background_noise)

        # SDK 2.x: voices.add was split into voices.ivc.create (instant
        # cloning) / voices.pvc.create (professional). Fall back to the
        # legacy name for older SDKs.
        ivc = getattr(sdk.voices, "ivc", None)
        if ivc is not None and hasattr(ivc, "create"):
            voice = ivc.create(**kwargs)
        else:
            voice = sdk.voices.add(**kwargs)
        return {
            "voice_id": getattr(voice, "voice_id", None),
            "name": getattr(voice, "name", name),
            "requires_verification": getattr(voice, "requires_verification", False),
        }
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        log.error("Voice cloning API error: %s", body)
        raise RuntimeError(f"Voice cloning failed: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Voice cloning failed: %s", exc)
        raise RuntimeError(f"Voice cloning failed: {exc}") from exc
    finally:
        for handle in handles:
            try:
                handle.close()
            except Exception:  # noqa: BLE001
                pass


def delete_voice(client: typing.Any, voice_id: str) -> bool:
    """Delete a cloned voice."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    try:
        sdk.voices.delete(voice_id)
        return True
    except Exception as exc:  # noqa: BLE001
        log.exception("Delete voice failed: %s", exc)
        raise RuntimeError(f"Delete voice failed: {exc}") from exc


def edit_voice(
    client: typing.Any,
    voice_id: str,
    name: typing.Optional[str] = None,
    description: typing.Optional[str] = None,
    labels: typing.Optional[typing.Dict[str, str]] = None,
) -> bool:
    """Edit voice metadata (name, description, labels)."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    kwargs: typing.Dict[str, typing.Any] = {}
    if description is not None:
        kwargs["description"] = description
    if labels is not None:
        kwargs["labels"] = labels
    try:
        # SDK 2.x renamed voices.edit -> voices.update, where ``name`` is
        # required. Fetch the current name when the caller didn't supply one.
        update_fn = getattr(sdk.voices, "update", None)
        if update_fn is not None:
            if name is None:
                name = getattr(sdk.voices.get(voice_id), "name", None)
            if not name:
                raise ValueError("Voice name is required to update a voice")
            update_fn(voice_id, name=name, **kwargs)
        else:
            if name is not None:
                kwargs["name"] = name
            sdk.voices.edit(voice_id, **kwargs)
        return True
    except Exception as exc:  # noqa: BLE001
        log.exception("Edit voice failed: %s", exc)
        raise RuntimeError(f"Edit voice failed: {exc}") from exc
