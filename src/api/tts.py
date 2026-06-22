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
    voice_id: str | None = None,
    model: str | None = None,
    voice_settings: dict | None = None,
    fmt: str = "mp3",
    *,
    language_code: str | None = None,
    seed: int | None = None,
    pronunciation_dictionary_locators: typing.Sequence[typing.Mapping[str, str]] | None = None,
    previous_text: str | None = None,
    next_text: str | None = None,
    previous_request_ids: typing.Sequence[str] | None = None,
    next_request_ids: typing.Sequence[str] | None = None,
    apply_text_normalization: str | None = None,
    apply_language_text_normalization: bool | None = None,
    enable_logging: bool | None = None,
    optimize_streaming_latency: int | None = None,
    use_pvc_as_ivc: bool | None = None,
) -> tuple[bytes, str]:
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
        language_code: ISO 639-1 code to enforce a language for the model
            and text normalization.
        seed: Integer 0-4294967295 for best-effort deterministic sampling.
        pronunciation_dictionary_locators: Up to 3 ``{id, version_id}`` dict
            locators applied in order.
        previous_text / next_text: Surrounding text for prosody continuity.
        previous_request_ids / next_request_ids: Up to 3 request IDs for
            long-form continuity (takes precedence over ``*_text``).
        apply_text_normalization: ``"auto"`` | ``"on"`` | ``"off"`` |
            ``"apply_english"``.
        apply_language_text_normalization: Language-specific normalization toggle.
        enable_logging: ``False`` enables zero-retention mode (enterprise only).
        optimize_streaming_latency: 0-4, higher = lower latency / less quality.
        use_pvc_as_ivc: Use PVC voices as IVC (legacy voices compatibility).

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

    vs_obj: VoiceSettings | None = None
    if voice_settings:
        try:
            vs_obj = VoiceSettings(**voice_settings)
        except Exception as exc:  # noqa: BLE001
            log.warning("Invalid voice_settings, ignoring: %s", exc)

    try:
        kwargs: dict[str, typing.Any] = {
            "voice_id": resolved_voice,
            "text": text,
            "output_format": output_format,
            "model_id": resolved_model,
        }
        if vs_obj is not None:
            kwargs["voice_settings"] = vs_obj
        if language_code:
            kwargs["language_code"] = language_code
        if seed is not None:
            kwargs["seed"] = int(seed)
        if pronunciation_dictionary_locators:
            kwargs["pronunciation_dictionary_locators"] = list(
                pronunciation_dictionary_locators
            )
        if previous_text is not None:
            kwargs["previous_text"] = previous_text
        if next_text is not None:
            kwargs["next_text"] = next_text
        if previous_request_ids:
            kwargs["previous_request_ids"] = list(previous_request_ids)
        if next_request_ids:
            kwargs["next_request_ids"] = list(next_request_ids)
        if apply_text_normalization is not None:
            kwargs["apply_text_normalization"] = apply_text_normalization
        if apply_language_text_normalization is not None:
            kwargs["apply_language_text_normalization"] = bool(
                apply_language_text_normalization
            )
        if enable_logging is not None:
            kwargs["enable_logging"] = bool(enable_logging)
        if optimize_streaming_latency is not None:
            kwargs["optimize_streaming_latency"] = int(optimize_streaming_latency)
        if use_pvc_as_ivc is not None:
            kwargs["use_pvc_as_ivc"] = bool(use_pvc_as_ivc)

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
    query: str | None = None,
) -> list[dict[str, typing.Any]]:
    """Return a list of available voices."""
    api_key = getattr(client, "api_key", None)
    wrapper = SDKWrapper.get_instance(api_key=api_key)

    try:
        response = wrapper.list_voices()
        voices_list = getattr(response, "voices", response)
        results: list[dict[str, typing.Any]] = []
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


def list_models(client: typing.Any) -> list[dict[str, typing.Any]]:
    """Return the list of TTS models available to the current account."""
    api_key = getattr(client, "api_key", None)
    wrapper = SDKWrapper.get_instance(api_key=api_key)

    try:
        models = wrapper.list_models()
        out: list[dict[str, typing.Any]] = []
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
