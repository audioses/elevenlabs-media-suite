"""Reusable voice picker widget: label + combobox + preview button.

Standardizes voice selection across TTS, Dialogue, Voice Changer, etc.
Every instance exposes an inline **Preview** button that streams the
voice's ``preview_url`` through the shared audio player and keeps a
small per-instance cache so repeated presses are cheap.
"""

from __future__ import annotations

import os
import tempfile
import threading
import typing

import wx

from api import voice_library as voice_lib_api
from ui import audio_player


Voice = typing.Dict[str, typing.Any]


class VoicePicker(wx.Panel):
    """Label + voice combobox + [Preview] button in a horizontal row.

    Usage::

        picker = VoicePicker(parent, label="&Voice:", name_prefix="ttsVoice")
        picker.set_voices(voices)
        vid = picker.selected_voice_id()
    """

    def __init__(
        self,
        parent: wx.Window,
        *,
        label: str = "&Voice:",
        name_prefix: str = "voicePicker",
        combo_size: typing.Tuple[int, int] = (220, -1),
        show_preview: bool = True,
    ) -> None:
        super().__init__(parent)
        self._voices: typing.List[Voice] = []
        self._preview_cache: typing.Dict[str, str] = {}

        sizer = wx.BoxSizer(wx.HORIZONTAL)

        self.label = wx.StaticText(self, label=label, name=f"{name_prefix}Label")
        sizer.Add(
            self.label,
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )

        self.combo = wx.ComboBox(
            self,
            choices=["(no voices)"],
            style=wx.CB_READONLY,
            size=combo_size,
            name=f"{name_prefix}Combo",
        )
        self.combo.Bind(wx.EVT_COMBOBOX, self._on_combo_changed)
        sizer.Add(self.combo, proportion=1, flag=wx.RIGHT, border=6)

        self.preview_btn: typing.Optional[wx.Button] = None
        if show_preview:
            self.preview_btn = wx.Button(
                self, label="Pre&view", name=f"{name_prefix}Preview"
            )
            self.preview_btn.SetToolTip("Play a sample of the selected voice")
            self.preview_btn.Bind(wx.EVT_BUTTON, self._on_preview)
            self.preview_btn.Disable()
            sizer.Add(self.preview_btn, flag=wx.ALIGN_CENTER_VERTICAL)

        self.SetSizer(sizer)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_voices(self, voices: typing.Sequence[Voice]) -> None:
        """Replace the list of available voices."""
        self._voices = list(voices)
        labels: typing.List[str] = []
        for v in self._voices:
            name = v.get("name") or v.get("voice_id") or "?"
            vid = v.get("voice_id") or ""
            labels.append(f"{name} ({vid})" if vid else str(name))
        self.combo.Set(labels or ["(no voices)"])
        if self._voices:
            self.combo.SetSelection(0)
        self._refresh_preview_button()

    def append_voice(self, voice: Voice) -> None:
        """Add a voice and select it (used by cross-tab voice routing)."""
        self._voices.append(voice)
        name = voice.get("name") or voice.get("voice_id") or "?"
        vid = voice.get("voice_id") or ""
        label = f"{name} ({vid})" if vid else str(name)
        # Guard against the placeholder "(no voices)" entry.
        if self.combo.GetCount() == 1 and self.combo.GetString(0) == "(no voices)":
            self.combo.Set([label])
        else:
            self.combo.Append(label)
        self.combo.SetSelection(self.combo.GetCount() - 1)
        self._refresh_preview_button()

    def select_voice_id(self, voice_id: str) -> bool:
        """Select the entry whose ``voice_id`` matches. Returns True on hit."""
        for idx, v in enumerate(self._voices):
            if v.get("voice_id") == voice_id:
                self.combo.SetSelection(idx)
                self._refresh_preview_button()
                return True
        return False

    def selected_voice(self) -> typing.Optional[Voice]:
        idx = self.combo.GetSelection()
        if idx == wx.NOT_FOUND or idx >= len(self._voices):
            return None
        return self._voices[idx]

    def selected_voice_id(self) -> typing.Optional[str]:
        voice = self.selected_voice()
        if voice is None:
            # Fall back to parsing the free-text entry "Name (voice_id)".
            value = self.combo.GetValue()
            if "(" in value and value.endswith(")"):
                return value.split("(")[-1].rstrip(")")
            return None
        return voice.get("voice_id")

    def voices(self) -> typing.Tuple[Voice, ...]:
        return tuple(self._voices)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _on_combo_changed(self, _event: wx.Event) -> None:
        self._refresh_preview_button()

    def _refresh_preview_button(self) -> None:
        if self.preview_btn is None:
            return
        voice = self.selected_voice()
        self.preview_btn.Enable(bool(voice and voice.get("preview_url")))

    def _on_preview(self, _event: wx.Event) -> None:
        voice = self.selected_voice()
        if not voice:
            return
        preview_url = voice.get("preview_url")
        if not preview_url:
            return

        # CRITICAL: stop any previous playback first. simpleaudio cannot
        # cope with many concurrent one-shot streams on Windows and will
        # segfault the process after enough stacked previews — this is
        # the "eventually crashes" bug the user saw.
        try:
            audio_player.stop_all()
        except Exception:  # noqa: BLE001
            pass

        cached = self._preview_cache.get(preview_url)
        if cached and os.path.exists(cached):
            self._safe_play(cached)
            return

        if self.preview_btn is not None:
            self.preview_btn.Disable()

        def _worker() -> None:
            try:
                data = voice_lib_api.fetch_preview_bytes(preview_url)
                fd, path = tempfile.mkstemp(
                    suffix=".mp3", prefix="voice_preview_"
                )
                os.close(fd)
                with open(path, "wb") as fh:
                    fh.write(data)
            except Exception as exc:  # noqa: BLE001
                wx.CallAfter(self._preview_failed, str(exc))
                return
            self._preview_cache[preview_url] = path
            wx.CallAfter(self._safe_play, path)

        threading.Thread(
            target=_worker, daemon=True, name="voice-preview"
        ).start()

    def _preview_failed(self, message: str) -> None:
        self._refresh_preview_button()
        wx.MessageBox(
            f"Preview failed: {message}", "Preview", wx.OK | wx.ICON_WARNING
        )

    def _safe_play(self, path: str) -> None:
        self._refresh_preview_button()
        try:
            audio_player.play_file(path)
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(
                f"Playback failed: {exc}",
                "Preview",
                wx.OK | wx.ICON_WARNING,
            )


__all__ = ["VoicePicker", "Voice"]
