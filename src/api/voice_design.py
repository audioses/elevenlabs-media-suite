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
    text: str | None = None,
    *,
    model_id: str | None = None,
    output_format: str | None = None,
    auto_generate_text: bool | None = None,
    loudness: float | None = None,
    seed: int | None = None,
    guidance_scale: float | None = None,
    stream_previews: bool | None = None,
    should_enhance: bool | None = None,
    quality: float | None = None,
    reference_audio_base64: str | None = None,
    prompt_strength: float | None = None,
    remixing_session_id: str | None = None,
    remixing_session_iteration_id: str | None = None,
) -> tuple[bytes, str]:
    """Generate a preview of a designed voice.

    Args:
        client: Legacy ``ElevenLabsClient`` (used to obtain the API key).
        voice_description: Natural-language description of the desired voice
            (e.g. ``"An elderly British gentleman, warm and gravelly"``).
        text: Sample text the designed voice will speak in the preview
            (100-1000 chars). Optional when ``auto_generate_text=True``.
        model_id: Optional model override. ``eleven_ttv_v3`` or
            ``eleven_multilingual_ttv_v2``.
        output_format: SDK output format literal (e.g. ``mp3_44100_128``).
        auto_generate_text: Ask the API to generate suitable preview text
            from the description.
        loudness: Output volume -1 (quiet) to 1 (loud); 0 ≈ -24 LUFS.
        seed: Consistency seed for reproducible voice previews.
        guidance_scale: Prompt adherence. Lower = more creative, higher =
            closer to prompt but potentially robotic.
        stream_previews: Return preview IDs only; stream audio separately.
        should_enhance: Auto-expand short prompts with AI before generating.
        quality: Higher = better fidelity but less variety.
        reference_audio_base64: Base64 reference audio (``eleven_ttv_v3`` only).
        prompt_strength: 0-1 balance of prompt vs reference audio
            (``eleven_ttv_v3`` with reference audio only).
        remixing_session_id: Attach to an existing remixing session.
        remixing_session_iteration_id: Attach to a specific iteration.

    Returns:
        ``(audio_bytes, content_type)`` tuple.
    """
    if not voice_description:
        raise ValueError("voice_description is required")
    if not text and not auto_generate_text:
        raise ValueError("text is required unless auto_generate_text=True")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    kwargs: dict[str, typing.Any] = {
        "voice_description": voice_description,
    }
    if text:
        kwargs["text"] = text
    if model_id:
        kwargs["model_id"] = model_id
    if output_format:
        kwargs["output_format"] = output_format
    if auto_generate_text is not None:
        kwargs["auto_generate_text"] = bool(auto_generate_text)
    if loudness is not None:
        kwargs["loudness"] = float(loudness)
    if seed is not None:
        kwargs["seed"] = int(seed)
    if guidance_scale is not None:
        kwargs["guidance_scale"] = float(guidance_scale)
    if stream_previews is not None:
        kwargs["stream_previews"] = bool(stream_previews)
    if should_enhance is not None:
        kwargs["should_enhance"] = bool(should_enhance)
    if quality is not None:
        kwargs["quality"] = float(quality)
    if reference_audio_base64 is not None:
        # SDK field name is snake_case: ``reference_audio_base_64``.
        kwargs["reference_audio_base_64"] = reference_audio_base64
    if prompt_strength is not None:
        kwargs["prompt_strength"] = float(prompt_strength)
    if remixing_session_id is not None:
        kwargs["remixing_session_id"] = remixing_session_id
    if remixing_session_iteration_id is not None:
        kwargs["remixing_session_iteration_id"] = remixing_session_iteration_id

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

        # Normalise to bytes. SDK 2.x ``text_to_voice.design`` returns a
        # VoiceDesignPreviewResponse whose audio lives at
        # ``previews[i].audio_base_64`` (base64). Check that FIRST: a
        # pydantic model is iterable (yielding (field, value) tuples), so
        # the generic ``__iter__`` branch must come last or it corrupts the
        # response. Older/alternate builds may return raw bytes, a byte
        # generator, or a flat ``audio_base_64`` object.
        import base64

        content_type = "audio/mpeg"
        previews = getattr(result, "previews", None)
        if previews:
            preview = previews[0]
            audio_bytes = base64.b64decode(preview.audio_base_64)
            content_type = getattr(preview, "media_type", None) or content_type
        elif hasattr(result, "audio_base_64"):
            audio_bytes = base64.b64decode(result.audio_base_64)
        elif isinstance(result, (bytes, bytearray)):
            audio_bytes = bytes(result)
        elif hasattr(result, "__iter__") and not isinstance(result, (bytes, str)):
            audio_bytes = b"".join(result)
        else:
            raise RuntimeError("Unrecognised voice design response type")

        return audio_bytes, content_type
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
    audio_files: list[str] | None = None,
    name: str | None = None,
    description: str | None = None,
) -> tuple[bytes, str]:
    """Deprecated wrapper - use ``design_voice`` instead."""
    del audio_files, name
    return design_voice(
        client,
        voice_description=description or "A natural human voice",
        text=text,
    )
