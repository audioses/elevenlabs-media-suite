"""Robust, non-blocking audio playback helpers.

Design goals (release-grade):
- NEVER block the UI thread. Every public call returns quickly.
- NEVER crash the app: all backends are wrapped in try/except; errors are
  logged and raised only if *every* fallback fails.
- Handle non-ASCII paths (e.g. ``C:\\Users\\ömer\\...``) on Windows.
- Support wav, mp3, ogg, flac, m4a.

Backends, in order of preference:
    1. ``winsound`` on Windows for ``.wav`` (built-in, rock solid).
    2. ``simpleaudio`` (+ ``pydub`` decoding) for precise control.
    3. OS default player via ``os.startfile`` / ``open`` / ``xdg-open``.

Public API:
    play_file(path)            -- start playback (non-blocking, threaded)
    play_sfx(path)              -- alias of play_file, kept for compatibility
    play_music(path, loop)     -- start looping background music
    stop_music()                -- stop looping background music
    stop_all()                  -- stop music and any active one-shot play
    AudioPlayer.play_file/bytes -- class-style helpers for newer tabs
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
import threading
import typing

log = logging.getLogger("elevensdk.audio")

try:
    import simpleaudio as sa  # type: ignore
except Exception:  # pragma: no cover - optional dep
    sa = None

try:
    from pydub import AudioSegment  # type: ignore
except Exception:  # pragma: no cover - optional dep
    AudioSegment = None

if sys.platform.startswith("win"):
    try:
        import winsound  # type: ignore
    except Exception:  # pragma: no cover
        winsound = None
else:
    winsound = None


_AUDIO_LOCK = threading.Lock()
_ACTIVE_PLAY_OBJECTS: typing.List[typing.Any] = []

_music_state: typing.Dict[str, typing.Any] = {
    "thread": None,
    "stop_event": None,
    "current_path": None,
}


# ---------------------------------------------------------------------------
# Decoding helpers
# ---------------------------------------------------------------------------

def _decode_to_wave_object(path: str):
    """Best-effort decode to a ``simpleaudio.WaveObject``.

    Returns ``None`` if decoding is not possible.
    """
    if sa is None:
        return None

    # Raw WAV handled natively by simpleaudio.
    if path.lower().endswith(".wav"):
        try:
            return sa.WaveObject.from_wave_file(path)
        except Exception as exc:  # noqa: BLE001
            log.debug("simpleaudio WAV read failed for %s: %s", path, exc)

    # Everything else needs pydub (which needs ffmpeg for mp3/ogg/m4a).
    if AudioSegment is None:
        return None

    try:
        seg = AudioSegment.from_file(path)
    except Exception as exc:  # noqa: BLE001
        log.debug("pydub decode failed for %s: %s", path, exc)
        return None

    # simpleaudio supports 1 and 2 bytes_per_sample; coerce 24-bit to 16-bit.
    if seg.sample_width not in (1, 2):
        try:
            seg = seg.set_sample_width(2)
        except Exception as exc:  # noqa: BLE001
            log.debug("sample_width coerce failed: %s", exc)
            return None

    try:
        return sa.WaveObject(
            seg.raw_data,
            num_channels=seg.channels,
            bytes_per_sample=seg.sample_width,
            sample_rate=seg.frame_rate,
        )
    except Exception as exc:  # noqa: BLE001
        log.debug("WaveObject construction failed: %s", exc)
        return None


def _os_open(path: str) -> bool:
    """Open ``path`` with the OS default player. Non-blocking."""
    try:
        if sys.platform.startswith("win"):
            # os.startfile handles Unicode paths natively on Windows.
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


def _play_winsound_wav(path: str) -> bool:
    """Play a WAV file via ``winsound`` (Windows built-in, no deps)."""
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

def play_file(path: str) -> None:
    """Play an audio file without blocking the caller.

    Spawns a daemon thread that tries ``simpleaudio``, then ``winsound``
    (Windows wav), then the OS default player. Exceptions inside the
    worker are logged only - they can never crash the UI.
    """
    if not path:
        raise ValueError("path is required")
    if not os.path.exists(path):
        raise FileNotFoundError(path)

    def _worker() -> None:
        try:
            wave_obj = _decode_to_wave_object(path)
            if wave_obj is not None:
                try:
                    play_obj = wave_obj.play()
                    with _AUDIO_LOCK:
                        _ACTIVE_PLAY_OBJECTS.append(play_obj)
                    try:
                        play_obj.wait_done()
                    finally:
                        with _AUDIO_LOCK:
                            if play_obj in _ACTIVE_PLAY_OBJECTS:
                                _ACTIVE_PLAY_OBJECTS.remove(play_obj)
                    return
                except Exception as exc:  # noqa: BLE001
                    log.warning("simpleaudio playback error: %s", exc)

            if _play_winsound_wav(path):
                return

            if not _os_open(path):
                log.error("All playback backends failed for %s", path)
        except Exception as exc:  # noqa: BLE001
            log.exception("Unexpected playback error: %s", exc)

    threading.Thread(target=_worker, daemon=True, name="audio-play").start()


# Backwards-compatible alias. ``play_sfx`` used to be a separate short-sound
# path. Today ``play_file`` is already non-blocking, so they share code.
play_sfx = play_file


def _music_worker(
    path: str,
    loop: bool,
    stop_event: threading.Event,
) -> None:
    try:
        wave_obj = _decode_to_wave_object(path)
        if wave_obj is None:
            # Fall back to OS default player (one-shot only, no loop support).
            _os_open(path)
            return

        while not stop_event.is_set():
            try:
                play_obj = wave_obj.play()
            except Exception as exc:  # noqa: BLE001
                log.error("music play() failed: %s", exc)
                return

            with _AUDIO_LOCK:
                _ACTIVE_PLAY_OBJECTS.append(play_obj)
            try:
                # Poll is_done() manually: simpleaudio's wait_done has no
                # timeout parameter, so we sleep in short slices to remain
                # responsive to stop_event.
                while not stop_event.is_set() and not play_obj.is_done():
                    stop_event.wait(0.2)
                if stop_event.is_set():
                    try:
                        play_obj.stop()
                    except Exception:  # noqa: BLE001
                        pass
            finally:
                with _AUDIO_LOCK:
                    if play_obj in _ACTIVE_PLAY_OBJECTS:
                        _ACTIVE_PLAY_OBJECTS.remove(play_obj)

            if not loop:
                return
    except Exception as exc:  # noqa: BLE001
        log.exception("music worker crashed: %s", exc)


def play_music(path: str, loop: bool = True, volume: float = 1.0) -> None:
    """Start background music playback.

    ``volume`` is accepted for backward compatibility but ignored - applying
    gain reliably requires pydub which may not be installed.
    """
    del volume  # unused - kept for API stability
    if not os.path.exists(path):
        raise FileNotFoundError(path)

    stop_music()

    stop_event = threading.Event()
    worker = threading.Thread(
        target=_music_worker,
        args=(path, loop, stop_event),
        daemon=True,
        name="audio-music",
    )

    with _AUDIO_LOCK:
        _music_state["thread"] = worker
        _music_state["stop_event"] = stop_event
        _music_state["current_path"] = path

    worker.start()


def stop_music(timeout: float = 2.0) -> None:
    """Stop any background music. Safe to call when nothing is playing."""
    with _AUDIO_LOCK:
        thread = _music_state.get("thread")
        stop_event = _music_state.get("stop_event")
        _music_state["thread"] = None
        _music_state["stop_event"] = None
        _music_state["current_path"] = None

    if stop_event is not None:
        stop_event.set()

    if thread is not None and thread.is_alive():
        thread.join(timeout=timeout)


def stop_all() -> None:
    """Stop music and any fire-and-forget playback."""
    stop_music()
    if winsound is not None:
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:  # noqa: BLE001
            pass
    with _AUDIO_LOCK:
        for obj in list(_ACTIVE_PLAY_OBJECTS):
            try:
                obj.stop()
            except Exception:  # noqa: BLE001
                pass
        _ACTIVE_PLAY_OBJECTS.clear()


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
        # Note: tmp file is intentionally leaked into the OS temp dir so
        # the background player thread can read it. It will be cleaned up
        # by the OS on reboot.


__all__ = [
    "AudioPlayer",
    "play_file",
    "play_music",
    "play_sfx",
    "stop_all",
    "stop_music",
]
