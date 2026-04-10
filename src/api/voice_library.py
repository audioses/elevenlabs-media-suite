"""ElevenLabs Voice Library wrappers.

Covers the user's private voices, the public shared library (with all
the filter knobs sound designers actually need), and a helper to fetch
a voice preview audio clip for inline playback.
"""

from __future__ import annotations

import logging
import typing

import requests
from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.voice_library")


def _dump_voice(voice: typing.Any) -> typing.Dict[str, typing.Any]:
    if hasattr(voice, "model_dump"):
        return voice.model_dump()
    if isinstance(voice, dict):
        return voice
    return {
        "voice_id": getattr(voice, "voice_id", None),
        "name": getattr(voice, "name", None),
    }


def get_user_voices(api_key: typing.Optional[str] = None) -> typing.List[typing.Dict[str, typing.Any]]:
    """Return the caller's voices (default + owned + cloned)."""
    wrapper = SDKWrapper.get_instance(api_key=api_key)
    try:
        response = wrapper.list_voices()
        voices = getattr(response, "voices", response) or []
        return [_dump_voice(v) for v in voices]
    except ApiError as exc:
        raise RuntimeError(f"Failed to get user voices: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("get_user_voices failed: %s", exc)
        raise RuntimeError(f"Failed to get user voices: {exc}") from exc


def get_shared_voices(
    *,
    api_key: typing.Optional[str] = None,
    search: typing.Optional[str] = None,
    sort: typing.Optional[str] = None,
    category: typing.Optional[str] = None,
    gender: typing.Optional[str] = None,
    age: typing.Optional[str] = None,
    accent: typing.Optional[str] = None,
    language: typing.Optional[str] = None,
    use_cases: typing.Optional[typing.Sequence[str]] = None,
    descriptives: typing.Optional[typing.Sequence[str]] = None,
    featured: typing.Optional[bool] = None,
    page: int = 1,
    page_size: int = 30,
) -> typing.Dict[str, typing.Any]:
    """Query the public voice library with full filter support."""
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    kwargs: typing.Dict[str, typing.Any] = {"page": page, "page_size": page_size}
    if search:
        kwargs["search"] = search
    if sort:
        kwargs["sort"] = sort
    if category and category != "all":
        kwargs["category"] = category
    if gender and gender != "all":
        kwargs["gender"] = gender
    if age and age != "all":
        kwargs["age"] = age
    if accent:
        kwargs["accent"] = accent
    if language:
        kwargs["language"] = language
    if use_cases:
        kwargs["use_cases"] = list(use_cases)
    if descriptives:
        kwargs["descriptives"] = list(descriptives)
    if featured is not None:
        kwargs["featured"] = bool(featured)

    try:
        result = sdk.voices.get_shared(**kwargs)
        voices = getattr(result, "voices", []) or []
        return {
            "voices": [_dump_voice(v) for v in voices],
            "total_count": getattr(result, "total_count", len(voices)),
            "has_more": getattr(result, "has_more", False),
        }
    except ApiError as exc:
        raise RuntimeError(f"Failed to search voice library: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("get_shared_voices failed: %s", exc)
        raise RuntimeError(f"Failed to search voice library: {exc}") from exc


def get_voice(voice_id: str, api_key: typing.Optional[str] = None) -> typing.Dict[str, typing.Any]:
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    try:
        voice = sdk.voices.get(voice_id)
        return _dump_voice(voice)
    except ApiError as exc:
        raise RuntimeError(f"Failed to get voice: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("get_voice failed: %s", exc)
        raise RuntimeError(f"Failed to get voice: {exc}") from exc


# Hosts allowed for preview audio fetches. ElevenLabs serves previews
# from its main API domain and a Storage CDN. Anything else is rejected
# to avoid turning a hostile/corrupted API response into an SSRF.
_PREVIEW_HOST_SUFFIXES = (
    "elevenlabs.io",
    "elevenlabs.com",
    "storage.googleapis.com",
)

# Hard cap on preview downloads. A voice preview is a few hundred
# kilobytes at most; anything above 5 MB is either malicious or wrong.
_PREVIEW_MAX_BYTES = 5 * 1024 * 1024


def fetch_preview_bytes(preview_url: str, timeout: int = 20) -> bytes:
    """Download a voice's preview mp3 over HTTPS, with strict guards.

    - URL scheme must be ``https``.
    - Host must be on the approved ElevenLabs list.
    - Redirects are disabled so a 302 cannot move the fetch off-domain.
    - Body is streamed and capped at :data:`_PREVIEW_MAX_BYTES`.
    """
    if not preview_url:
        raise ValueError("preview_url is empty")

    from urllib.parse import urlparse

    parsed = urlparse(preview_url)
    if parsed.scheme != "https":
        raise ValueError(f"Refusing non-HTTPS preview URL: {preview_url}")
    host = (parsed.hostname or "").lower()
    if not any(host == suffix or host.endswith("." + suffix) for suffix in _PREVIEW_HOST_SUFFIXES):
        raise ValueError(f"Refusing preview URL from untrusted host: {host!r}")

    resp = requests.get(preview_url, timeout=timeout, allow_redirects=False, stream=True)
    try:
        if resp.status_code >= 400:
            raise RuntimeError(f"Preview fetch failed with HTTP {resp.status_code}")
        chunks: typing.List[bytes] = []
        total = 0
        for chunk in resp.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > _PREVIEW_MAX_BYTES:
                raise RuntimeError("Preview exceeds maximum allowed size (5 MB)")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        resp.close()
