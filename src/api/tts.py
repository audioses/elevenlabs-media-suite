"""ElevenLabs Text-to-Speech wrapper."""

from __future__ import annotations

import logging
import typing

from elevenlabs import VoiceSettings
from elevenlabs.core import ApiError

from .models import LATEST, resolve_model
from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.tts")

# ElevenLabs' public ``Rachel`` voice - a safe default when no voice is
# selected. Users will usually pick their own voice from the library.
DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"

OUTPUT_FORMATS = {
    "mp3": "mp3_44100_128",
    "mp3_high": "mp3_44100_192",
    "wav": "pcm_44100",
    "pcm": "pcm_44100",
    "ulaw": "ulaw_8000",
}


def synthesize_text(
    client: typing.Any,
    text: str,
    voice_id: typing.Optional[str] = None,
    model: typing.Optional[str] = None,
    voice_settings: typing.Optional[dict] = None,
    fmt: str = "mp3",
) -> typing.Tuple[bytes, str]:
    """Convert ``text`` to audio bytes via ElevenLabs TTS.

    Args:
        client: Legacy client (used to obtain API key).
        text: Text to synthesize.
        voice_id: Target voice ID. Falls back to ``DEFAULT_VOICE_ID``.
        model: Optional model ID. ``None`` or ``"latest (recommended)"``
            resolves to the latest recommended TTS model.
        voice_settings: Optional dict with ``stability``, ``similarity_boost``,
            ``style``, ``use_speaker_boost``.
        fmt: Short format alias (see ``OUTPUT_FORMATS``).

    Returns:
        ``(audio_bytes, content_type)``.
    """
    if not text:
        raise ValueError("text is required")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    resolved_voice = voice_id or DEFAULT_VOICE_ID
    output_format = OUTPUT_FORMATS.get(fmt, "mp3_44100_128")
    resolved_model = resolve_model("tts", model) or LATEST["tts"]

    vs_obj: typing.Optional[VoiceSettings] = None
    if voice_settings:
        try:
            vs_obj = VoiceSettings(**voice_settings)
        except Exception as exc:  # noqa: BLE001
            log.warning("Invalid voice_settings, ignoring: %s", exc)

    try:
        kwargs: typing.Dict[str, typing.Any] = {
            "voice_id": resolved_voice,
            "text": text,
            "output_format": output_format,
            "model_id": resolved_model,
        }
        if vs_obj is not None:
            kwargs["voice_settings"] = vs_obj

        audio_stream = sdk.text_to_speech.convert(**kwargs)
        audio_bytes = b"".join(audio_stream)
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        log.error("TTS API error: %s", body)
        raise RuntimeError(f"TTS failed: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("TTS failed: %s", exc)
        raise RuntimeError(f"TTS failed: {exc}") from exc

    content_type = "audio/wav" if output_format.startswith("pcm") else "audio/mpeg"
    return audio_bytes, content_type


def list_voices(
    client: typing.Any,
    query: typing.Optional[str] = None,
) -> typing.List[typing.Dict[str, typing.Any]]:
    """Return a list of available voices."""
    api_key = getattr(client, "api_key", None)
    wrapper = SDKWrapper.get_instance(api_key=api_key)

    try:
        response = wrapper.list_voices()
        voices_list = getattr(response, "voices", response)
        results: typing.List[typing.Dict[str, typing.Any]] = []
        for voice in voices_list:
            vid = getattr(voice, "voice_id", None)
            if not vid:
                continue
            results.append(
                {
                    "id": vid,
                    "voice_id": vid,
                    "name": getattr(voice, "name", vid),
                    "preview_url": getattr(voice, "preview_url", None),
                    "category": getattr(voice, "category", None),
                    "description": getattr(voice, "description", None),
                }
            )
        if query:
            q = query.lower()
            results = [v for v in results if q in (v.get("name") or "").lower()]
        return results
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        log.error("List voices API error: %s", body)
        raise RuntimeError(f"Failed to list voices: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("List voices failed: %s", exc)
        raise RuntimeError(f"Failed to list voices: {exc}") from exc


def list_models(client: typing.Any) -> typing.List[typing.Dict[str, typing.Any]]:
    """Return the list of TTS models available to the current account."""
    api_key = getattr(client, "api_key", None)
    wrapper = SDKWrapper.get_instance(api_key=api_key)

    try:
        models = wrapper.list_models()
        out: typing.List[typing.Dict[str, typing.Any]] = []
        for model in models:
            out.append(
                {
                    "model_id": getattr(model, "model_id", None),
                    "name": getattr(model, "name", None),
                    "description": getattr(model, "description", None),
                    "languages": [
                        getattr(lang, "name", getattr(lang, "language_id", str(lang)))
                        for lang in getattr(model, "languages", []) or []
                    ],
                    "can_do_voice_conversion": getattr(
                        model, "can_do_voice_conversion", None
                    ),
                    "can_do_text_to_speech": getattr(
                        model, "can_do_text_to_speech", None
                    ),
                }
            )
        return out
    except Exception as exc:  # noqa: BLE001
        log.exception("List models failed: %s", exc)
        raise RuntimeError(f"Failed to list models: {exc}") from exc
