"""Voice Isolation tab - extract a voice from noisy audio."""

from __future__ import annotations

import os
import typing

import wx

from api import voice_isolation
from config import logger as app_logger
from config import storage
from ui.audio_player import play_file
from ui.media_controls import MediaControls


class VoiceIsolationPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.voice_isolation")
        self.latest_audio_path: typing.Optional[str] = None
        self._build_ui()

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Voice Isolation", name="voiceIsolationHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        hbox = wx.BoxSizer(wx.HORIZONTAL)
        hbox.Add(
            wx.StaticText(self, label="&Input audio:", name="isolationInputLabel"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.file_picker = wx.FilePickerCtrl(
            self,
            message="Select audio file",
            wildcard="Audio files (*.mp3;*.wav;*.m4a;*.flac;*.ogg)|*.mp3;*.wav;*.m4a;*.flac;*.ogg",
            name="isolationInputPicker",
        )
        hbox.Add(self.file_picker, proportion=1, flag=wx.EXPAND)
        vbox.Add(hbox, flag=wx.EXPAND | wx.ALL, border=10)

        self.controls = MediaControls(
            self,
            on_generate=self.on_isolate,
            on_play=self.on_play,
            on_save=self.on_save,
            show_play_sfx=False,
            show_play_music=False,
        )
        if self.controls.generate_btn is not None:
            self.controls.generate_btn.SetLabel("Isolate &Voice")
        vbox.Add(self.controls, flag=wx.CENTER | wx.ALL, border=10)

        self.status_text = wx.StaticText(self, label="Ready.", name="isolationStatus")
        vbox.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=10)

        self.SetSizer(vbox)

    def _set_status(self, message: str) -> None:
        wx.CallAfter(self.status_text.SetLabel, message)

    def on_isolate(self, event: wx.Event) -> None:
        path = self.file_picker.GetPath()
        if not path or not os.path.exists(path):
            wx.MessageBox("Please select a valid audio file.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        self.controls.disable_all()
        self._set_status(f"Isolating voice from {os.path.basename(path)}...")
        self.log.info("Voice isolation started: %s", path)

        def job() -> typing.Any:
            try:
                audio_bytes, content_type = voice_isolation.isolate_voice(self.client, path)
                out_path = storage.create_asset_file(
                    "voices", suffix=".mp3", prefix="elevenlabs_isolated_"
                )
                with open(out_path, "wb") as fh:
                    fh.write(audio_bytes)
                return {"path": out_path, "content_type": content_type}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._on_error, result["error"])
                return
            wx.CallAfter(self._on_success, result.get("path"))

        self.job_queue.submit(job, callback=done)

    def _on_success(self, path: typing.Optional[str]) -> None:
        self.latest_audio_path = path
        self._set_status(f"Done. Saved to {path}")
        self.log.info("Voice isolation finished: %s", path)
        self.controls.enable_playback_controls()
        if self.controls.generate_btn is not None:
            self.controls.generate_btn.Enable()

    def _on_error(self, message: str) -> None:
        self._set_status(f"Error: {message}")
        self.log.error("Voice isolation failed: %s", message)
        self.controls.enable_all()
        wx.MessageBox(f"Voice isolation failed:\n{message}", "Error", wx.OK | wx.ICON_ERROR)

    def on_play(self, event: wx.Event) -> None:
        if not self.latest_audio_path:
            return
        try:
            play_file(self.latest_audio_path)
        except Exception as exc:  # noqa: BLE001
            self.log.error("Playback failed: %s", exc)
            wx.MessageBox(f"Playback failed: {exc}", "Error", wx.OK | wx.ICON_ERROR)

    def on_save(self, event: wx.Event) -> None:
        if not self.latest_audio_path:
            return
        with wx.FileDialog(
            self,
            "Save isolated audio",
            wildcard="MP3 files (*.mp3)|*.mp3",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            dest = dlg.GetPath()
            try:
                with open(self.latest_audio_path, "rb") as src, open(dest, "wb") as dst:
                    dst.write(src.read())
                self._set_status(f"Saved to {dest}")
            except Exception as exc:  # noqa: BLE001
                self.log.error("Save failed: %s", exc)
                wx.MessageBox(f"Save failed: {exc}", "Error", wx.OK | wx.ICON_ERROR)
