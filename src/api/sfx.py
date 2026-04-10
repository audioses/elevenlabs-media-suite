"""ElevenLabs Text-to-Sound-Effects wrapper."""

from __future__ import annotations

import logging
import typing

from elevenlabs.core import ApiError

from .models import LATEST, resolve_model
from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.sfx")


def generate_sfx(
    text: str,
    *,
    duration_seconds: typing.Optional[float] = None,
    prompt_influence: typing.Optional[float] = None,
    loop: typing.Optional[bool] = None,
    output_format: str = "mp3_44100_128",
    model_id: typing.Optional[str] = None,
    api_key: typing.Optional[str] = None,
) -> typing.Tuple[bytes, str]:
    """Generate a sound effect from a natural-language prompt.

    Args:
        text: Prompt describing the desired sound.
        duration_seconds: Target clip length in seconds (optional).
        prompt_influence: How tightly to follow the prompt (0–1).
        loop: If ``True``, the generation is trimmed/crossfaded for
            seamless looping — ideal for ambience beds.
        output_format: SDK output-format literal (default
            ``mp3_44100_128``).
        model_id: Optional override; defaults to the latest SFX model.
        api_key: API key override.
    """
    if not text:
        raise ValueError("text must be provided for SFX generation")

    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    resolved_model = resolve_model("sfx", model_id) or LATEST["sfx"]

    kwargs: typing.Dict[str, typing.Any] = {
        "text": text,
        "model_id": resolved_model,
        "output_format": output_format,
    }
    if duration_seconds is not None:
        kwargs["duration_seconds"] = float(duration_seconds)
    if prompt_influence is not None:
        kwargs["prompt_influence"] = float(prompt_influence)
    if loop is not None:
        kwargs["loop"] = bool(loop)

    try:
        audio_stream = sdk.text_to_sound_effects.convert(**kwargs)
        audio_bytes = b"".join(audio_stream)
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        log.error("SFX API error: %s", body)
        raise RuntimeError(f"SFX generation failed: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("SFX failed: %s", exc)
        raise RuntimeError(f"SFX generation failed: {exc}") from exc

    content_type = "audio/wav" if output_format.startswith(("pcm", "wav")) else "audio/mpeg"
    return audio_bytes, content_type
