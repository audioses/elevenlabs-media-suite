"""ElevenLabs Forced Alignment wrapper.

Forced alignment takes an audio file and the transcript text and returns
word/character-level timestamps - useful for subtitle generation and
scoring reading fluency.
"""

from __future__ import annotations

import logging
import os
import typing

from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.forced_alignment")


def align(
    client: typing.Any,
    audio_file_path: str,
    text: str,
) -> typing.Dict[str, typing.Any]:
    """Run forced alignment on ``audio_file_path`` against ``text``.

    Returns a dict with word/character-level alignment data.
    """
    if not os.path.exists(audio_file_path):
        raise FileNotFoundError(audio_file_path)
    if not text:
        raise ValueError("text is required")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    try:
        with open(audio_file_path, "rb") as fh:
            endpoint = getattr(sdk, "forced_alignment", None)
            if endpoint is None:
                raise RuntimeError("SDK does not expose forced_alignment")
            create_fn = getattr(endpoint, "create", None) or getattr(
                endpoint, "align", None
            )
            if create_fn is None:
                raise RuntimeError("SDK forced_alignment has no create/align method")
            result = create_fn(file=fh, text=text)

        # Normalise the response to a plain dict for UI consumption.
        if hasattr(result, "model_dump"):
            return result.model_dump()
        if hasattr(result, "dict"):
            return result.dict()
        if isinstance(result, dict):
            return result
        return {"raw": str(result)}
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        log.error("Forced alignment API error: %s", body)
        raise RuntimeError(f"Forced alignment failed: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Forced alignment failed: %s", exc)
        raise RuntimeError(f"Forced alignment failed: {exc}") from exc


def to_srt(alignment: typing.Dict[str, typing.Any]) -> str:
    """Convert an alignment dict to SRT subtitle format."""
    words = alignment.get("words") or alignment.get("characters") or []
    if not words:
        return ""

    lines: typing.List[str] = []
    current: typing.List[typing.Dict[str, typing.Any]] = []
    group_start = None
    counter = 1

    def _flush() -> None:
        nonlocal counter, current, group_start
        if not current:
            return
        start = group_start or current[0].get("start", 0.0)
        end = current[-1].get("end", start + 1.0)
        text = "".join(str(w.get("text", "")) for w in current).strip()
        lines.append(str(counter))
        lines.append(f"{_srt_time(start)} --> {_srt_time(end)}")
        lines.append(text)
        lines.append("")
        counter += 1
        current = []
        group_start = None

    for word in words:
        if not current:
            group_start = word.get("start", 0.0)
        current.append(word)
        text = "".join(str(w.get("text", "")) for w in current)
        if len(text) > 60 or text.endswith((".", "!", "?")):
            _flush()
    _flush()
    return "\n".join(lines)


def _srt_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
