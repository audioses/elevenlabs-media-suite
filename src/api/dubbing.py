"""Helpers for ElevenLabs Dubbing API."""

from __future__ import annotations

import os
import typing

from .sdk_client import SDKWrapper


def dub_video(
    client: typing.Any,
    file_path: str | None = None,
    target_lang: str = "en",
    source_lang: str | None = None,
    *,
    name: str | None = None,
    source_url: str | None = None,
    num_speakers: int | None = None,
    watermark: bool | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    highest_resolution: bool | None = None,
    drop_background_audio: bool | None = None,
    use_profanity_filter: bool | None = None,
    dubbing_studio: bool | None = None,
    disable_voice_cloning: bool | None = None,
    mode: str | None = None,
    target_accent: str | None = None,
    csv_file_path: str | None = None,
    csv_fps: float | None = None,
    foreground_audio_file_path: str | None = None,
    background_audio_file_path: str | None = None,
) -> str:
    """Start a dubbing project for a video or audio file.

    Args:
        client: Legacy client (for API key).
        file_path: Path to the source file. Either this or ``source_url``
            must be provided.
        target_lang: Target language code (e.g. ``"en"``, ``"es"``).
        source_lang: Source language code (``None`` = auto-detect).
        name: Project name shown in the dashboard.
        source_url: HTTPS URL alternative to ``file_path``.
        num_speakers: Number of speakers in the source (``0`` or ``None``
            = auto-detect, max 32).
        watermark: Apply an ElevenLabs watermark to the output.
        start_time / end_time: Millisecond range of the source to dub.
        highest_resolution: Use highest-available output resolution.
        drop_background_audio: Strip background audio from the dub.
        use_profanity_filter: Censor profanities in the translation (beta).
        dubbing_studio: Create the project for editing in Dubbing Studio.
        disable_voice_cloning: Use library voices instead of cloning the
            source speakers.
        mode: ``"automatic"`` | ``"manual"``.
        target_accent: Experimental accent override.
        csv_file_path: CSV-based dubbing workflow (overrides auto transcript).
        csv_fps: Frame rate used by the CSV file.
        foreground_audio_file_path / background_audio_file_path: Split
            foreground/background stems to provide alongside the CSV.

    Returns:
        ``dubbing_id``.
    """
    if not file_path and not source_url:
        raise ValueError("Provide either file_path or source_url")
    if file_path and not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    kwargs: dict[str, typing.Any] = {
        "target_lang": target_lang,
    }
    if source_lang is not None:
        kwargs["source_lang"] = source_lang
    if name is not None:
        kwargs["name"] = name
    if source_url is not None:
        kwargs["source_url"] = source_url
    if num_speakers is not None:
        kwargs["num_speakers"] = int(num_speakers)
    if watermark is not None:
        kwargs["watermark"] = bool(watermark)
    if start_time is not None:
        kwargs["start_time"] = int(start_time)
    if end_time is not None:
        kwargs["end_time"] = int(end_time)
    if highest_resolution is not None:
        kwargs["highest_resolution"] = bool(highest_resolution)
    if drop_background_audio is not None:
        kwargs["drop_background_audio"] = bool(drop_background_audio)
    if use_profanity_filter is not None:
        kwargs["use_profanity_filter"] = bool(use_profanity_filter)
    if dubbing_studio is not None:
        kwargs["dubbing_studio"] = bool(dubbing_studio)
    if disable_voice_cloning is not None:
        kwargs["disable_voice_cloning"] = bool(disable_voice_cloning)
    if mode is not None:
        kwargs["mode"] = mode
    if target_accent is not None:
        kwargs["target_accent"] = target_accent
    if csv_fps is not None:
        kwargs["csv_fps"] = float(csv_fps)

    open_handles: list[typing.IO[bytes]] = []
    try:
        if file_path:
            main_fh = open(file_path, "rb")
            open_handles.append(main_fh)
            kwargs["file"] = main_fh
        if csv_file_path:
            csv_fh = open(csv_file_path, "rb")
            open_handles.append(csv_fh)
            kwargs["csv_file"] = csv_fh
        if foreground_audio_file_path:
            fg_fh = open(foreground_audio_file_path, "rb")
            open_handles.append(fg_fh)
            kwargs["foreground_audio_file"] = fg_fh
        if background_audio_file_path:
            bg_fh = open(background_audio_file_path, "rb")
            open_handles.append(bg_fh)
            kwargs["background_audio_file"] = bg_fh

        # SDK <2.x exposes ``dub_a_video_or_an_audio_file``; newer builds
        # alias it as ``create``. Try the legacy name first so existing
        # installations keep working.
        create_fn = getattr(sdk.dubbing, "dub_a_video_or_an_audio_file", None) or getattr(
            sdk.dubbing, "create", None
        )
        if create_fn is None:
            raise RuntimeError("SDK does not expose a dubbing create endpoint")
        response = create_fn(**kwargs)
        return response.dubbing_id
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Dubbing failed: {exc}") from exc
    finally:
        for fh in open_handles:
            try:
                fh.close()
            except Exception:  # noqa: BLE001
                pass


def get_dubbing_status(client: typing.Any, dubbing_id: str) -> str:
    """Get the status of a dubbing project."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    try:
        # SDK 2.x renamed get_dubbing_project_metadata -> get.
        get_fn = getattr(sdk.dubbing, "get", None)
        if get_fn is None:
            get_fn = sdk.dubbing.get_dubbing_project_metadata
        metadata = get_fn(dubbing_id=dubbing_id)
        return metadata.status
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Failed to get dubbing status: {exc}") from exc


def get_dubbed_file(
    client: typing.Any,
    dubbing_id: str,
    language_code: str,
) -> tuple[bytes, str]:
    """Download the dubbed file."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    try:
        # SDK 2.x moved get_dubbed_file -> dubbing.audio.get.
        audio = getattr(sdk.dubbing, "audio", None)
        if audio is not None and hasattr(audio, "get"):
            response_iter = audio.get(dubbing_id, language_code)
        else:
            response_iter = sdk.dubbing.get_dubbed_file(
                dubbing_id=dubbing_id,
                language_code=language_code,
            )
        file_bytes = b"".join(response_iter)
        return file_bytes, "application/octet-stream"
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Failed to download dubbed file: {exc}") from exc
