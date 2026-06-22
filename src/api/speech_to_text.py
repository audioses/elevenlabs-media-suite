"""Helpers for ElevenLabs Speech-to-Text (Scribe) operations."""

from __future__ import annotations

import os
import typing

from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper


def transcribe(
    client: typing.Any,
    audio_file_path: str | None = None,
    model_id: str | None = None,
    language_code: str | None = None,
    tag_audio_events: bool = False,
    *,
    cloud_storage_url: str | None = None,
    num_speakers: int | None = None,
    timestamps_granularity: str | None = None,
    diarize: bool | None = None,
    diarization_threshold: float | None = None,
    additional_formats: typing.Sequence[typing.Any] | None = None,
    file_format: str | None = None,
    temperature: float | None = None,
    seed: int | None = None,
    webhook: bool | None = None,
    webhook_id: str | None = None,
    use_multi_channel: bool | None = None,
    enable_logging: bool | None = None,
) -> typing.Any:
    """Transcribe an audio file using ElevenLabs Speech-to-Text API.

    Args:
        client: Legacy client (used for API key retrieval).
        audio_file_path: Path to the audio file (mutually exclusive with
            ``cloud_storage_url``).
        model_id: Model ID (e.g. ``scribe_v2``).
        language_code: ISO-639-1/3 language code.
        tag_audio_events: Tag (laughter), (footsteps), etc.
        cloud_storage_url: HTTPS URL of the audio to transcribe (up to 2 GB).
        num_speakers: Max speakers (1-32). ``None`` uses model max.
        timestamps_granularity: ``"none"`` | ``"word"`` | ``"character"``.
        diarize: Annotate speaker per segment.
        diarization_threshold: 0-1, higher = fewer predicted speakers.
            Only applies when ``diarize=True`` and ``num_speakers`` is unset.
        additional_formats: Extra export formats (srt, docx, pdf, html,
            txt, segmented_json).
        file_format: ``"pcm_s16le_16"`` (low-latency) or ``"other"``.
        temperature: 0-2 output randomness.
        seed: 0-2147483647 best-effort deterministic sampling.
        webhook: Deliver result via webhook instead of inline response.
        webhook_id: Specific webhook to deliver to (requires ``webhook=True``).
        use_multi_channel: Process audio channels as separate streams.
        enable_logging: ``False`` enables zero-retention mode (enterprise).

    Returns:
        Transcription object with ``.text`` and related metadata.
    """
    if not audio_file_path and not cloud_storage_url:
        raise ValueError("Provide either audio_file_path or cloud_storage_url")
    if audio_file_path and not os.path.exists(audio_file_path):
        raise FileNotFoundError(f"Audio file not found: {audio_file_path}")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    kwargs: dict[str, typing.Any] = {
        "model_id": model_id,
        "language_code": language_code,
        "tag_audio_events": tag_audio_events,
    }
    if num_speakers is not None:
        kwargs["num_speakers"] = int(num_speakers)
    if timestamps_granularity is not None:
        kwargs["timestamps_granularity"] = timestamps_granularity
    if diarize is not None:
        kwargs["diarize"] = bool(diarize)
    if diarization_threshold is not None:
        kwargs["diarization_threshold"] = float(diarization_threshold)
    if additional_formats is not None:
        kwargs["additional_formats"] = list(additional_formats)
    if file_format is not None:
        kwargs["file_format"] = file_format
    if temperature is not None:
        kwargs["temperature"] = float(temperature)
    if seed is not None:
        kwargs["seed"] = int(seed)
    if webhook is not None:
        kwargs["webhook"] = bool(webhook)
    if webhook_id is not None:
        kwargs["webhook_id"] = webhook_id
    if use_multi_channel is not None:
        kwargs["use_multi_channel"] = bool(use_multi_channel)
    if enable_logging is not None:
        kwargs["enable_logging"] = bool(enable_logging)
    if cloud_storage_url:
        kwargs["cloud_storage_url"] = cloud_storage_url

    try:
        if cloud_storage_url and not audio_file_path:
            return sdk.speech_to_text.convert(**kwargs)
        with open(audio_file_path, "rb") as audio_file:  # type: ignore[arg-type]
            kwargs["file"] = audio_file
            return sdk.speech_to_text.convert(**kwargs)
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Transcription failed: {exc}") from exc
