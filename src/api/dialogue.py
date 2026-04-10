"""ElevenLabs Text to Dialogue wrapper.

Text-to-Dialogue is distinct from plain TTS: you hand the model a
sequence of ``(voice_id, text)`` pairs and it delivers them as a single,
natural multi-speaker performance with shared prosody and turn-taking.
The SDK endpoint is ``sdk.text_to_dialogue.convert(inputs=[DialogueInput])``.

Audio tags (``[laughing]``, ``[whispering]``…) are honoured inside each
line's text.
"""

from __future__ import annotations

import logging
import typing

from elevenlabs.core import ApiError

try:
    from elevenlabs.types.dialogue_input import DialogueInput
except Exception:  # pragma: no cover - SDK may rename in the future
    DialogueInput = None  # type: ignore[assignment]

from .models import LATEST, resolve_model
from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.dialogue")


def _build_inputs(entries: typing.Sequence[typing.Mapping[str, str]]) -> typing.List[typing.Any]:
    if DialogueInput is None:
        # If the SDK class is missing, fall back to plain dicts — the
        # current Python SDK accepts both.
        return [{"text": e["text"], "voice_id": e["voice_id"]} for e in entries]
    return [DialogueInput(text=e["text"], voice_id=e["voice_id"]) for e in entries]


def generate_dialogue(
    entries: typing.Sequence[typing.Mapping[str, str]],
    *,
    model: typing.Optional[str] = None,
    output_format: str = "mp3_44100_128",
    api_key: typing.Optional[str] = None,
) -> typing.Tuple[bytes, str]:
    """Render a multi-speaker dialogue.

    Args:
        entries: ``[{"text": "...", "voice_id": "..."}, ...]``. Each entry
            becomes one spoken line. Ordering is preserved.
        model: Model ID, defaults to the latest dialogue model
            (``eleven_v3``) when ``None`` or ``"latest (recommended)"``.
        output_format: One of the SDK's supported audio formats.
        api_key: Optional API key override.

    Returns:
        ``(audio_bytes, content_type)``.
    """
    if not entries:
        raise ValueError("entries must contain at least one line")
    for idx, entry in enumerate(entries):
        if not entry.get("text"):
            raise ValueError(f"entry #{idx + 1} is missing 'text'")
        if not entry.get("voice_id"):
            raise ValueError(f"entry #{idx + 1} is missing 'voice_id'")

    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    resolved_model = resolve_model("dialogue", model) or LATEST["dialogue"]
    inputs = _build_inputs(entries)

    kwargs: typing.Dict[str, typing.Any] = {
        "inputs": inputs,
        "model_id": resolved_model,
        "output_format": output_format,
    }

    try:
        audio_stream = sdk.text_to_dialogue.convert(**kwargs)
        audio_bytes = b"".join(audio_stream)
    except ApiError as exc:
        body = getattr(exc, "body", str(exc))
        log.error("Dialogue API error: %s", body)
        raise RuntimeError(f"Dialogue generation failed: {body}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Dialogue failed: %s", exc)
        raise RuntimeError(f"Dialogue generation failed: {exc}") from exc

    content_type = "audio/wav" if output_format.startswith(("pcm", "wav")) else "audio/mpeg"
    return audio_bytes, content_type


# ----------------------------------------------------------------------
# Legacy single-speaker wrapper retained for backwards compatibility with
# any existing call sites.
# ----------------------------------------------------------------------
def generate_single_line(
    text: str,
    voice_id: str,
    *,
    model: typing.Optional[str] = None,
    api_key: typing.Optional[str] = None,
) -> typing.Tuple[bytes, str]:
    """Convenience wrapper: one speaker, one line."""
    return generate_dialogue(
        [{"text": text, "voice_id": voice_id}],
        model=model,
        api_key=api_key,
    )
