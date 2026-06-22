"""ElevenLabs Music wrapper.

Wraps ``sdk.music.compose`` and ``sdk.music.composition_plan.create`` so
the UI can work with either a plain prompt or a structured
:class:`elevenlabs.types.music_prompt.MusicPrompt`. Also exposes simple
``load_plan`` / ``save_plan`` helpers for on-disk composition plan JSON
(important for music editors who iterate on sections).
"""

from __future__ import annotations

import json
import logging
import os
import typing

from elevenlabs.core import ApiError

try:
    from elevenlabs.types.music_prompt import MusicPrompt
except Exception:  # pragma: no cover
    MusicPrompt = None  # type: ignore[assignment]

from .models import LATEST, resolve_model
from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.music")


def _plan_to_dict(plan: typing.Any) -> dict[str, typing.Any]:
    if plan is None:
        return {}
    if hasattr(plan, "model_dump"):
        return plan.model_dump()
    if hasattr(plan, "dict"):
        return plan.dict()  # pydantic v1
    if isinstance(plan, dict):
        return plan
    return {"raw": str(plan)}


def _normalize_section(sec: typing.Any) -> typing.Any:
    """Coerce a section dict into the shape ``SongSection`` requires.

    The UI editor and older on-disk plans use loose keys (``name``,
    ``styles``, ``duration``) and store ``lines`` as a single string. The
    SDK's ``SongSection`` requires ``section_name``, ``positive_local_styles``,
    ``negative_local_styles`` (both ``List[str]``), an ``int`` ``duration_ms``
    and a ``List[str]`` ``lines`` — so a plan built in the UI used to fail
    validation silently and break compose. Normalising here fixes that.
    """
    if not isinstance(sec, dict):
        return sec
    out = dict(sec)

    out["section_name"] = str(out.get("section_name") or out.get("name") or "section")
    out.pop("name", None)

    def _as_str_list(value: typing.Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, (list, tuple)):
            return [str(v) for v in value]
        return [str(value)]

    out["positive_local_styles"] = _as_str_list(
        out.get("positive_local_styles") or out.get("styles")
    )
    out.pop("styles", None)
    out["negative_local_styles"] = _as_str_list(out.get("negative_local_styles"))

    try:
        out["duration_ms"] = int(out.get("duration_ms") or out.get("duration") or 0)
    except (TypeError, ValueError):
        out["duration_ms"] = 0
    out.pop("duration", None)

    lines = out.get("lines")
    if lines is None:
        lines = out.get("lyrics")
    if isinstance(lines, str):
        lines = lines.splitlines()
    out["lines"] = _as_str_list(lines)
    out.pop("lyrics", None)
    return out


def _normalize_plan(data: typing.Mapping[str, typing.Any]) -> dict[str, typing.Any]:
    if not isinstance(data, dict):
        return data
    out = dict(data)
    out.setdefault("positive_global_styles", [])
    out.setdefault("negative_global_styles", [])
    out["sections"] = [_normalize_section(s) for s in (out.get("sections") or [])]
    return out


def _dict_to_plan(data: typing.Mapping[str, typing.Any]) -> typing.Any:
    """Convert a plain dict to a validated :class:`MusicPrompt` if the SDK
    provides the type; otherwise return a normalized dict."""
    normalized = _normalize_plan(data)
    if MusicPrompt is None:
        return normalized
    try:
        return MusicPrompt.model_validate(normalized)
    except Exception as exc:  # noqa: BLE001
        log.warning("Composition plan failed validation, sending as-is: %s", exc)
        return normalized


def create_composition_plan(
    prompt: str,
    duration_seconds: float = 10.0,
    *,
    source_composition_plan: typing.Mapping[str, typing.Any] | None = None,
    model: str | None = None,
    api_key: str | None = None,
) -> dict[str, typing.Any]:
    """Create a composition plan from a prompt, optionally remixing an
    existing plan."""
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    resolved_model = resolve_model("music", model) or LATEST["music"]
    ms = int(duration_seconds * 1000)

    kwargs: dict[str, typing.Any] = {
        "prompt": prompt,
        "music_length_ms": ms,
        "model_id": resolved_model,
    }
    if source_composition_plan:
        kwargs["source_composition_plan"] = _dict_to_plan(source_composition_plan)

    try:
        plan = sdk.music.composition_plan.create(**kwargs)
        return _plan_to_dict(plan)
    except ApiError as exc:
        raise RuntimeError(f"Composition plan failed: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Composition plan failed: %s", exc)
        raise RuntimeError(f"Composition plan failed: {exc}") from exc


def generate_music(
    prompt: str | None = None,
    composition_plan: typing.Mapping[str, typing.Any] | None = None,
    duration_seconds: float = 10.0,
    *,
    force_instrumental: bool = False,
    respect_sections_durations: bool = True,
    model: str | None = None,
    output_format: str = "mp3_44100_128",
    api_key: str | None = None,
    store_for_inpainting: bool | None = None,
    sign_with_c2pa: bool | None = None,
    seed: int | None = None,
) -> bytes:
    """Generate music from a prompt OR a composition plan.

    Args:
        prompt: Simple text prompt (mutually exclusive with ``composition_plan``).
        composition_plan: Structured plan produced by
            ``create_composition_plan``.
        duration_seconds: Track length (3-600s), ignored when a composition
            plan is supplied and ``respect_sections_durations`` is ``True``.
        force_instrumental: Guarantee the song has no vocals. Prompt mode only.
        respect_sections_durations: Enforce per-section durations from the
            composition plan exactly. Composition-plan mode only.
        store_for_inpainting: Persist the generation for later inpainting
            (enterprise only).
        sign_with_c2pa: Sign MP3 output with C2PA provenance metadata.
        seed: Integer for best-effort deterministic generation.
    """
    if not (prompt or composition_plan):
        raise ValueError("Either prompt or composition_plan must be provided")

    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    resolved_model = resolve_model("music", model) or LATEST["music"]
    ms = int(duration_seconds * 1000)

    kwargs: dict[str, typing.Any] = {
        "music_length_ms": ms,
        "model_id": resolved_model,
        "output_format": output_format,
        "force_instrumental": bool(force_instrumental),
        "respect_sections_durations": bool(respect_sections_durations),
    }
    if composition_plan:
        kwargs["composition_plan"] = _dict_to_plan(composition_plan)
    elif prompt:
        kwargs["prompt"] = prompt
    if seed is not None:
        kwargs["seed"] = int(seed)
    if store_for_inpainting is not None:
        kwargs["store_for_inpainting"] = bool(store_for_inpainting)
    if sign_with_c2pa is not None:
        # Python SDK exposes this as ``sign_with_c_2_pa`` (snake_case
        # of the OpenAPI field ``signWithC2pa``).
        kwargs["sign_with_c_2_pa"] = bool(sign_with_c2pa)

    try:
        audio_generator = sdk.music.compose(**kwargs)
        return b"".join(audio_generator)
    except ApiError as exc:
        raise RuntimeError(f"Music generation failed: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Music generation failed: %s", exc)
        raise RuntimeError(f"Music generation failed: {exc}") from exc


# ----------------------------------------------------------------------
# On-disk composition plan helpers
# ----------------------------------------------------------------------
def save_plan(path: str, plan: typing.Mapping[str, typing.Any]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, indent=2, ensure_ascii=False)


# Composition plans are small structured JSON. Anything above ~1 MB is
# either malformed or hostile.
_PLAN_MAX_BYTES = 1_000_000


def load_plan(path: str) -> dict[str, typing.Any]:
    """Load a composition plan from disk with light validation.

    Raises ``ValueError`` on oversized files, unreadable JSON, or a
    top-level value that is not a JSON object. This keeps malformed or
    maliciously-crafted plan files from crashing the UI deep inside
    pydantic validation.
    """
    size = os.path.getsize(path)
    if size > _PLAN_MAX_BYTES:
        raise ValueError(f"Plan file too large ({size} bytes; max {_PLAN_MAX_BYTES})")
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Plan file must contain a JSON object at the top level")
    return data


def separate_stems(
    audio_path: str,
    *,
    api_key: str | None = None,
) -> dict[str, bytes]:
    """Split a music file into stems (if the SDK/account supports it)."""
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    fn = getattr(sdk.music, "separate_stems", None)
    if fn is None:
        raise RuntimeError("SDK does not expose music.separate_stems")
    with open(audio_path, "rb") as fh:
        return fn(audio=fh)
