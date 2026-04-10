"""Voice Design tab - generate a new voice from a natural-language prompt."""

from __future__ import annotations

import os
import typing

import wx

from api import voice_design
from config import logger as app_logger
from config import storage
from ui.audio_player import play_file
from ui.media_controls import MediaControls


class VoiceDesignPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.voice_design")
        self.latest_audio_path: typing.Optional[str] = None
        self._build_ui()

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Voice Design", name="voiceDesignHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        subtitle = wx.StaticText(
            self,
            label="Describe the voice you want, then enter sample text to hear a preview.",
            name="voiceDesignSubtitle",
        )
        vbox.Add(subtitle, flag=wx.LEFT | wx.RIGHT | wx.BOTTOM, border=10)

        vbox.Add(
            wx.StaticText(self, label="&Description:", name="voiceDesignDescriptionLabel"),
            flag=wx.LEFT | wx.TOP,
            border=10,
        )
        self.desc_ctrl = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE,
            size=(-1, 80),
            name="voiceDesignDescriptionInput",
        )
        self.desc_ctrl.SetHint("e.g. A warm elderly British narrator, slightly gravelly")
        vbox.Add(self.desc_ctrl, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        vbox.Add(
            wx.StaticText(self, label="Sample &text:", name="voiceDesignTextLabel"),
            flag=wx.LEFT | wx.TOP,
            border=10,
        )
        self.text_ctrl = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE,
            size=(-1, 80),
            name="voiceDesignTextInput",
            value="This is a preview of the generated voice.",
        )
        vbox.Add(self.text_ctrl, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        self.controls = MediaControls(
            self,
            on_generate=self.on_generate,
            on_play=self.on_play,
            on_save=self.on_save,
            show_play_sfx=False,
            show_play_music=False,
        )
        if self.controls.generate_btn is not None:
            self.controls.generate_btn.SetLabel("&Generate Voice Preview")
        vbox.Add(self.controls, flag=wx.ALL, border=10)

        self.status_text = wx.StaticText(self, label="Ready.", name="voiceDesignStatus")
        vbox.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=10)

        self.SetSizer(vbox)

    def _set_status(self, msg: str) -> None:
        wx.CallAfter(self.status_text.SetLabel, msg)

    def on_generate(self, event: wx.Event) -> None:
        description = self.desc_ctrl.GetValue().strip()
        text = self.text_ctrl.GetValue().strip()
        if not description:
            wx.MessageBox("Please enter a voice description.", "Validation", wx.OK | wx.ICON_WARNING)
            return
        if not text:
            wx.MessageBox("Please enter sample text.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        self.controls.disable_all()
        self._set_status("Designing voice...")
        self.log.info("Voice design started")

        def job() -> typing.Any:
            try:
                audio_bytes, _ = voice_design.design_voice(
                    self.client, voice_description=description, text=text
                )
                out_path = storage.create_asset_file(
                    "voices", suffix=".mp3", prefix="elevenlabs_design_"
                )
                with open(out_path, "wb") as fh:
                    fh.write(audio_bytes)
                return {"path": out_path}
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
        self._set_status(f"Preview ready: {path}")
        self.log.info("Voice design finished: %s", path)
        self.controls.enable_playback_controls()
        if self.controls.generate_btn is not None:
            self.controls.generate_btn.Enable()

    def _on_error(self, message: str) -> None:
        self._set_status(f"Error: {message}")
        self.log.error("Voice design failed: %s", message)
        self.controls.enable_all()
        wx.MessageBox(f"Voice design failed:\n{message}", "Error", wx.OK | wx.ICON_ERROR)

    def on_play(self, event: wx.Event) -> None:
        if not self.latest_audio_path:
            return
        try:
            play_file(self.latest_audio_path)
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(f"Playback failed: {exc}", "Error", wx.OK | wx.ICON_ERROR)

    def on_save(self, event: wx.Event) -> None:
        if not self.latest_audio_path:
            return
        with wx.FileDialog(
            self,
            "Save voice preview",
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
                wx.MessageBox(f"Save failed: {exc}", "Error", wx.OK | wx.ICON_ERROR)
