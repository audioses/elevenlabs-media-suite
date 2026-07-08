"""Helpers for ElevenLabs Speech-to-Speech (voice changer) operations."""

from __future__ import annotations

import typing

from elevenlabs import VoiceSettings
from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper


def convert(
    client: typing.Any,
    audio_file_path: str,
    voice_id: str,
    model_id: str | None = None,
    *,
    output_format: str = "mp3_44100_128",
    voice_settings: typing.Mapping[str, typing.Any] | None = None,
    seed: int | None = None,
    remove_background_noise: bool | None = None,
    file_format: str | None = None,
    enable_logging: bool | None = None,
    optimize_streaming_latency: int | None = None,
) -> tuple[bytes, str]:
    """Convert speech-to-speech using the native ElevenLabs SDK.

    Args:
        client: Legacy client passed from UI (used to retrieve API key).
        audio_file_path: Path to the input audio file.
        voice_id: Target Voice ID.
        model_id: Model ID to use (e.g. ``eleven_multilingual_sts_v2``).
        output_format: SDK output-format literal (default ``mp3_44100_128``).
        voice_settings: Per-request overrides (stability, similarity_boost,
            style, use_speaker_boost).
        seed: Integer 0-4294967295 for best-effort deterministic sampling.
        remove_background_noise: If ``True``, isolate the voice from
            background noise before conversion.
        file_format: ``"pcm_s16le_16"`` (low-latency raw PCM input) or
            ``"other"``.
        enable_logging: ``False`` enables zero-retention mode (enterprise).
        optimize_streaming_latency: 0-4 latency/quality trade-off.

    Returns:
        ``(audio_bytes, content_type)``.
    """
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    # The SDK's speech_to_speech.convert is a multipart request: voice_settings
    # must be a JSON-encoded string, not a VoiceSettings object / dict.
    vs_json: str | None = None
    if voice_settings:
        try:
            vs_json = VoiceSettings(**dict(voice_settings)).model_dump_json(
                exclude_none=True
            )
        except Exception:  # noqa: BLE001
            vs_json = None

    try:
        with open(audio_file_path, "rb") as audio_file:
            kwargs: dict[str, typing.Any] = {
                "voice_id": voice_id,
                "audio": audio_file,
                "model_id": model_id,
                "output_format": output_format,
            }
            if vs_json is not None:
                kwargs["voice_settings"] = vs_json
            if seed is not None:
                kwargs["seed"] = int(seed)
            if remove_background_noise is not None:
                kwargs["remove_background_noise"] = bool(remove_background_noise)
            if file_format is not None:
                kwargs["file_format"] = file_format
            if enable_logging is not None:
                kwargs["enable_logging"] = bool(enable_logging)
            if optimize_streaming_latency is not None:
                kwargs["optimize_streaming_latency"] = int(optimize_streaming_latency)

            audio_stream = sdk.speech_to_speech.convert(**kwargs)
            audio_bytes = b"".join(audio_stream)

        content_type = (
            "audio/wav" if output_format.startswith(("pcm", "wav")) else "audio/mpeg"
        )
        return audio_bytes, content_type
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        raise RuntimeError(f"Speech-to-Speech failed: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"SDK Speech-to-Speech conversion failed: {exc}") from exc
