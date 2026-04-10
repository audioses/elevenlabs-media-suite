"""ElevenLabs Voice Design wrapper.

Voice Design creates a brand-new voice from a natural-language
description. This is distinct from Voice Cloning, which uploads sample
audio - see ``voice_cloning.py`` for that workflow.
"""

from __future__ import annotations

import logging
import typing

from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.voice_design")


def design_voice(
    client: typing.Any,
    voice_description: str,
    text: str,
    *,
    model_id: typing.Optional[str] = None,
) -> typing.Tuple[bytes, str]:
    """Generate a preview of a designed voice.

    Args:
        client: Legacy ``ElevenLabsClient`` (used to obtain the API key).
        voice_description: Natural-language description of the desired voice
            (e.g. ``"An elderly British gentleman, warm and gravelly"``).
        text: Sample text that the designed voice will speak in the preview.
        model_id: Optional model override.

    Returns:
        ``(audio_bytes, content_type)`` tuple.
    """
    if not voice_description:
        raise ValueError("voice_description is required")
    if not text:
        raise ValueError("text is required")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    kwargs: typing.Dict[str, typing.Any] = {
        "voice_description": voice_description,
        "text": text,
    }
    if model_id:
        kwargs["model_id"] = model_id

    try:
        # The SDK exposes voice design on ``text_to_voice`` (newer SDK builds)
        # or ``voice_generation`` (older builds). Try both.
        endpoint = getattr(sdk, "text_to_voice", None) or getattr(
            sdk, "voice_generation", None
        )
        if endpoint is None:
            raise RuntimeError("SDK does not expose a voice design endpoint")

        design_fn = getattr(endpoint, "design", None) or getattr(
            endpoint, "generate", None
        )
        if design_fn is None:
            raise RuntimeError("SDK endpoint is missing design/generate method")

        result = design_fn(**kwargs)

        # Normalise to bytes - some SDKs return a generator, some a response
        # object with ``.audio_base_64`` / ``.preview_url``.
        if hasattr(result, "__iter__") and not isinstance(result, (bytes, str)):
            audio_bytes = b"".join(result)
        elif isinstance(result, (bytes, bytearray)):
            audio_bytes = bytes(result)
        elif hasattr(result, "audio_base_64"):
            import base64

            audio_bytes = base64.b64decode(result.audio_base_64)
        else:
            raise RuntimeError("Unrecognised voice design response type")

        return audio_bytes, "audio/mpeg"
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        log.error("Voice design API error: %s", body)
        raise RuntimeError(f"Voice design failed: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Voice design failed: %s", exc)
        raise RuntimeError(f"Voice design failed: {exc}") from exc


# Backward-compat shim so older call sites keep working.
def generate_voice(
    client: typing.Any,
    text: str,
    audio_files: typing.Optional[typing.List[str]] = None,
    name: typing.Optional[str] = None,
    description: typing.Optional[str] = None,
) -> typing.Tuple[bytes, str]:
    """Deprecated wrapper - use ``design_voice`` instead."""
    del audio_files, name
    return design_voice(
        client,
        voice_description=description or "A natural human voice",
        text=text,
    )
