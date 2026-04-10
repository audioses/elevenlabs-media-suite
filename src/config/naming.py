"""Meaningful asset file naming.

Generates filenames like ``fire_ambient-001-a1b2c3.mp3`` from a user
prompt, so sound designers can find a generation without opening every
temp file. A ``.json`` sidecar with the prompt and generation settings is
written next to every asset for traceability.

Conventions
-----------
- ``slug``       first 2–3 alphanumeric words of the prompt, lowercased
- ``counter``    3-digit per-slug counter (scans the directory)
- ``shortid``    6 hex chars from ``uuid.uuid4`` — prevents collisions
                 across parallel generations or multiple app instances
"""

from __future__ import annotations

import json
import logging
import os
import re
import typing
import unicodedata
import uuid

from . import storage as _storage

log = logging.getLogger("elevensdk.naming")

# Only well-known asset category names are allowed. This guards against
# a future call site passing user-controlled input that could escape the
# asset root. All current callers use one of these literals.
_ALLOWED_CATEGORIES = {"sounds", "music", "voices", "dialogue"}

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_COUNTER_RE_TMPL = r"^{slug}-(\d+)-[0-9a-f]{{6}}\.[A-Za-z0-9]+$"


def slugify(prompt: str, max_words: int = 3) -> str:
    """Return a filesystem-safe slug built from the first ``max_words``.

    Strips diacritics, drops punctuation, lowercases and joins with
    underscores. Empty/whitespace-only prompts return ``"untitled"``.
    """
    if not prompt:
        return "untitled"
    # Normalise accented chars so "café" becomes "cafe".
    normal = unicodedata.normalize("NFKD", prompt).encode("ascii", "ignore").decode("ascii")
    cleaned = _SLUG_RE.sub(" ", normal.lower()).strip()
    if not cleaned:
        return "untitled"
    words = cleaned.split()
    slug = "_".join(words[:max_words])[:48]
    return slug or "untitled"


def _next_counter(directory: str, slug: str) -> int:
    """Scan ``directory`` for previous files with the same slug and return
    the next free 1-based counter."""
    if not os.path.isdir(directory):
        return 1
    pattern = re.compile(_COUNTER_RE_TMPL.format(slug=re.escape(slug)))
    highest = 0
    try:
        for entry in os.listdir(directory):
            match = pattern.match(entry)
            if match:
                try:
                    highest = max(highest, int(match.group(1)))
                except ValueError:
                    continue
    except OSError:
        return 1
    return highest + 1


def build_filename(slug: str, counter: int, suffix: str) -> str:
    """Build ``slug-NNN-XXXXXX.ext``. ``suffix`` may or may not include the
    leading dot."""
    if not suffix.startswith("."):
        suffix = "." + suffix
    shortid = uuid.uuid4().hex[:6]
    return f"{slug}-{counter:03d}-{shortid}{suffix}"


def next_asset_path(
    category: str,
    prompt: str,
    suffix: str,
    *,
    meta: typing.Optional[typing.Dict[str, typing.Any]] = None,
) -> typing.Tuple[str, str]:
    """Pick a fresh ``(audio_path, meta_path)`` under the category dir.

    If ``meta`` is provided, it is written as a sidecar JSON alongside the
    audio file (the audio file itself is NOT created — callers write
    bytes themselves after generation finishes).
    """
    if category not in _ALLOWED_CATEGORIES:
        raise ValueError(
            f"Unknown asset category {category!r}. "
            f"Expected one of {sorted(_ALLOWED_CATEGORIES)}."
        )
    directory = _storage.ensure_asset_dir(category)
    slug = slugify(prompt)
    counter = _next_counter(directory, slug)
    name = build_filename(slug, counter, suffix)
    audio_path = os.path.join(directory, name)
    meta_path = os.path.splitext(audio_path)[0] + ".json"
    if meta is not None:
        write_sidecar(meta_path, meta)
    return audio_path, meta_path


def write_sidecar(meta_path: str, data: typing.Dict[str, typing.Any]) -> None:
    """Write the metadata sidecar JSON. Never raises: logged and swallowed
    because losing metadata must not drop audio generations."""
    try:
        os.makedirs(os.path.dirname(meta_path), exist_ok=True)
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False, default=str)
    except Exception:
        log.warning("Could not write sidecar %s", meta_path, exc_info=True)
