"""Simple, crash-resistant audio playback.

This module deliberately avoids ``simpleaudio`` and ``pydub``/``ffmpeg``.
Those stacks can segfault the host process on Windows when streams are
started in quick succession, and a segfault leaves no Python traceback —
the UI just disappears. That is what this module is here to prevent.

Backends, in order of preference:

1. **Windows MCI** via ``winmm.dll`` / ``mciSendStringW`` (Windows only).
   MCI is part of Windows, handles ``mp3``, ``wav``, ``wma`` and ``mid``
   natively, and is strictly single-stream per alias — we only ever keep
   one alias alive so there is nothing to stack up or leak.
2. **winsound** for ``.wav`` files on Windows (also built in).
3. **OS default player** via ``os.startfile`` / ``open`` / ``xdg-open``.

Public API (kept stable so existing callers do not need to change):

    play_file(path)            -- start playback (non-blocking)
    play_sfx(path)             -- alias of ``play_file``
    play_music(path, loop)     -- start looping playback
    stop_music()               -- stop looping playback
    stop_all()                 -- stop everything
    AudioPlayer.play_file/bytes
"""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import tempfile
import threading
import typing

log = logging.getLogger("elevensdk.audio")


# ---------------------------------------------------------------------------
# winsound (Windows built-in, WAV only)
# ---------------------------------------------------------------------------
if sys.platform.startswith("win"):
    try:
        import winsound  # type: ignore
    except Exception:  # pragma: no cover
        winsound = None
else:
    winsound = None


# ---------------------------------------------------------------------------
# MCI backend (Windows, supports mp3/wav/wma via winmm.dll)
# ---------------------------------------------------------------------------
class _MCIBackend:
    """Tiny wrapper around ``mciSendStringW``.

    Guarantees a single active alias at a time. Thread-safe: every public
    method takes ``_lock`` before touching ``_alias``.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._alias: typing.Optional[str] = None
        self._counter = 0
        self._mci = None
        if sys.platform.startswith("win"):
            try:
                self._mci = ctypes.windll.winmm.mciSendStringW  # type: ignore[attr-defined]
                self._mci.argtypes = [
                    ctypes.c_wchar_p,
                    ctypes.c_wchar_p,
                    ctypes.c_uint,
                    ctypes.c_void_p,
                ]
                self._mci.restype = ctypes.c_uint
            except Exception as exc:  # pragma: no cover - Windows only
                log.debug("MCI unavailable: %s", exc)
                self._mci = None

    @property
    def available(self) -> bool:
        return self._mci is not None

    # -- private helpers -------------------------------------------------
    def _send(self, command: str) -> int:
        if self._mci is None:
            return 1
        buf = ctypes.create_unicode_buffer(256)
        try:
            return int(self._mci(command, buf, 255, None))
        except Exception as exc:  # noqa: BLE001
            log.debug("mciSendStringW raised: %s", exc)
            return 1

    def _close_current_locked(self) -> None:
        if self._alias is None:
            return
        alias = self._alias
        self._alias = None
        # "stop" before "close" - if a stream is still playing, close
        # without stop can hang.
        self._send(f"stop {alias}")
        self._send(f"close {alias}")

    # -- public API ------------------------------------------------------
    def stop(self) -> None:
        with self._lock:
            self._close_current_locked()

    def play(self, path: str, *, repeat: bool = False) -> bool:
        """Open and play ``path``. Returns True on success."""
        if not self.available:
            return False
        with self._lock:
            # Always tear down the previous alias first.
            self._close_current_locked()

            self._counter += 1
            alias = f"omcplay{self._counter}"

            # MCI paths must be quoted, and certain characters (spaces,
            # non-ASCII) are fine with mciSendStringW. Use a type hint
            # for mp3/wav so MCI picks the right driver even if the
            # extension is unusual.
            ext = os.path.splitext(path)[1].lower()
            type_hint = ""
            if ext in (".mp3", ".wma"):
                type_hint = " type mpegvideo"
            elif ext == ".wav":
                type_hint = " type waveaudio"

            rc = self._send(f'open "{path}"{type_hint} alias {alias}')
            if rc != 0:
                # Retry without the type hint in case the driver name
                # does not match the actual file.
                rc = self._send(f'open "{path}" alias {alias}')
            if rc != 0:
                log.debug("MCI open failed (%s) for %s", rc, path)
                return False

            play_cmd = f"play {alias}"
            if repeat:
                play_cmd += " repeat"
            rc = self._send(play_cmd)
            if rc != 0:
                log.debug("MCI play failed (%s) for %s", rc, path)
                self._send(f"close {alias}")
                return False

            self._alias = alias
            return True


_mci = _MCIBackend()


# ---------------------------------------------------------------------------
# Fallback: OS default player
# ---------------------------------------------------------------------------
def _os_open(path: str) -> bool:
    """Open ``path`` with the OS default player. Non-blocking."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(  # noqa: S603
                ["open", path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        subprocess.Popen(  # noqa: S603
            ["xdg-open", path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as exc:  # noqa: BLE001
        log.error("OS open failed for %s: %s", path, exc)
        return False


def _winsound_play_wav(path: str) -> bool:
    if winsound is None:
        return False
    if not path.lower().endswith(".wav"):
        return False
    try:
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        return True
    except Exception as exc:  # noqa: BLE001
        log.debug("winsound play failed for %s: %s", path, exc)
        return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
_PLAY_LOCK = threading.Lock()


def play_file(path: str) -> None:
    """Play an audio file without blocking.

    Any previously active one-shot playback is stopped first. This is
    strictly single-stream: calling :func:`play_file` twice in a row
    replaces the first clip with the second, it does not mix them.
    """
    if not path:
        raise ValueError("path is required")
    if not os.path.exists(path):
        raise FileNotFoundError(path)

    with _PLAY_LOCK:
        # Try MCI first (Windows mp3/wav, zero third-party deps).
        try:
            if _mci.play(path):
                return
        except Exception as exc:  # noqa: BLE001
            log.debug("MCI backend raised: %s", exc)

        # Try winsound for wav on Windows.
        try:
            if _winsound_play_wav(path):
                return
        except Exception as exc:  # noqa: BLE001
            log.debug("winsound backend raised: %s", exc)

        # Last resort: the OS default player.
        if not _os_open(path):
            log.error("All playback backends failed for %s", path)


# Backwards-compatible alias.
play_sfx = play_file


# ---------------------------------------------------------------------------
# Looping music
# ---------------------------------------------------------------------------
_music_lock = threading.Lock()
_music_active = False


def play_music(path: str, loop: bool = True, volume: float = 1.0) -> None:
    """Start background music playback.

    ``volume`` is accepted for backward compatibility but ignored — MCI
    volume control is an opt-in feature and we want zero surprises.
    """
    del volume  # unused - kept for API stability
    if not os.path.exists(path):
        raise FileNotFoundError(path)

    global _music_active
    with _music_lock:
        # Reuse the MCI backend for looping playback. MCI supports a
        # native 'repeat' flag so we do not need a polling worker thread.
        if _mci.available and _mci.play(path, repeat=loop):
            _music_active = True
            return

        # Fallback: just open one-shot. Looping is not supported.
        if _winsound_play_wav(path) or _os_open(path):
            _music_active = True
            return

        log.error("play_music: no backend could play %s", path)


def stop_music(timeout: float = 2.0) -> None:
    """Stop any background music. Safe to call when nothing is playing."""
    del timeout  # MCI stop is synchronous and instant.
    global _music_active
    with _music_lock:
        try:
            _mci.stop()
        except Exception as exc:  # noqa: BLE001
            log.debug("MCI stop raised: %s", exc)
        if winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:  # noqa: BLE001
                pass
        _music_active = False


def stop_all() -> None:
    """Stop music and any fire-and-forget playback."""
    # MCI only has one alias at a time so stopping it stops everything.
    try:
        _mci.stop()
    except Exception as exc:  # noqa: BLE001
        log.debug("MCI stop raised: %s", exc)
    if winsound is not None:
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:  # noqa: BLE001
            pass
    global _music_active
    _music_active = False


class AudioPlayer:
    """Class-style helper used by newer tabs."""

    @staticmethod
    def play_file(path: str) -> None:
        play_file(path)

    @staticmethod
    def play_bytes(data: bytes, suffix: str = ".mp3") -> None:
        """Write ``data`` to a temp file and play it."""
        if not data:
            raise ValueError("no audio data")
        fd, tmp_path = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        try:
            with open(tmp_path, "wb") as fh:
                fh.write(data)
            play_file(tmp_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except Exception:  # noqa: BLE001
                pass
            raise
        # tmp file intentionally left in the OS temp dir so the MCI
        # backend can keep reading it; OS cleans it up on reboot.


__all__ = [
    "AudioPlayer",
    "play_file",
    "play_music",
    "play_sfx",
    "stop_all",
    "stop_music",
]
