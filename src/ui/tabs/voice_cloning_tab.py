"""Voice Cloning tab - upload samples to create a cloned voice."""

from __future__ import annotations

import os
import typing

import wx

from api import voice_cloning
from config import logger as app_logger


class VoiceCloningPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.voice_cloning")
        self.sample_paths: typing.List[str] = []
        self._build_ui()

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Voice Cloning (IVC)", name="voiceCloningHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        name_row = wx.BoxSizer(wx.HORIZONTAL)
        name_row.Add(
            wx.StaticText(self, label="Voice &name:", name="cloningNameLabel"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.name_ctrl = wx.TextCtrl(self, name="cloningNameInput")
        name_row.Add(self.name_ctrl, proportion=1, flag=wx.EXPAND)
        vbox.Add(name_row, flag=wx.EXPAND | wx.ALL, border=10)

        vbox.Add(
            wx.StaticText(self, label="&Description (optional):", name="cloningDescLabel"),
            flag=wx.LEFT | wx.TOP,
            border=10,
        )
        self.desc_ctrl = wx.TextCtrl(
            self, style=wx.TE_MULTILINE, size=(-1, 60), name="cloningDescInput"
        )
        vbox.Add(self.desc_ctrl, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        vbox.Add(
            wx.StaticText(self, label="Audio &samples:", name="cloningSamplesLabel"),
            flag=wx.LEFT | wx.TOP,
            border=10,
        )
        self.samples_list = wx.ListBox(self, choices=[], size=(-1, 140), name="cloningSamplesList")
        vbox.Add(self.samples_list, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        add_btn = wx.Button(self, label="&Add sample...", name="cloningAddButton")
        add_btn.Bind(wx.EVT_BUTTON, self.on_add_sample)
        btn_row.Add(add_btn, flag=wx.RIGHT, border=8)

        remove_btn = wx.Button(self, label="&Remove sample", name="cloningRemoveButton")
        remove_btn.Bind(wx.EVT_BUTTON, self.on_remove_sample)
        btn_row.Add(remove_btn, flag=wx.RIGHT, border=8)

        self.clone_btn = wx.Button(self, label="&Clone voice", name="cloningSubmitButton")
        self.clone_btn.Bind(wx.EVT_BUTTON, self.on_clone)
        btn_row.Add(self.clone_btn)
        vbox.Add(btn_row, flag=wx.ALL, border=10)

        self.status_text = wx.StaticText(self, label="Ready.", name="cloningStatus")
        vbox.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=10)

        self.SetSizer(vbox)

    def _set_status(self, msg: str) -> None:
        wx.CallAfter(self.status_text.SetLabel, msg)

    def on_add_sample(self, event: wx.Event) -> None:
        with wx.FileDialog(
            self,
            "Select audio sample(s)",
            wildcard="Audio files (*.mp3;*.wav;*.m4a;*.flac)|*.mp3;*.wav;*.m4a;*.flac",
            style=wx.FD_OPEN | wx.FD_MULTIPLE,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            for path in dlg.GetPaths():
                if path not in self.sample_paths:
                    self.sample_paths.append(path)
                    self.samples_list.Append(os.path.basename(path))

    def on_remove_sample(self, event: wx.Event) -> None:
        idx = self.samples_list.GetSelection()
        if idx == wx.NOT_FOUND:
            return
        self.samples_list.Delete(idx)
        del self.sample_paths[idx]

    def on_clone(self, event: wx.Event) -> None:
        name = self.name_ctrl.GetValue().strip()
        if not name:
            wx.MessageBox("Please enter a voice name.", "Validation", wx.OK | wx.ICON_WARNING)
            return
        if not self.sample_paths:
            wx.MessageBox("Please add at least one audio sample.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        description = self.desc_ctrl.GetValue().strip() or None
        samples = list(self.sample_paths)

        self.clone_btn.Disable()
        self._set_status("Uploading samples & cloning voice...")
        self.log.info("Cloning voice '%s' with %d samples", name, len(samples))

        def job() -> typing.Any:
            try:
                return voice_cloning.clone_voice(
                    self.client, name=name, audio_files=samples, description=description
                )
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._on_error, result["error"])
                return
            wx.CallAfter(self._on_success, result)

        self.job_queue.submit(job, callback=done)

    def _on_success(self, result: typing.Dict[str, typing.Any]) -> None:
        voice_id = result.get("voice_id", "?")
        self._set_status(f"Cloned! Voice ID: {voice_id}")
        self.log.info("Voice cloned: %s", voice_id)
        self.clone_btn.Enable()
        wx.MessageBox(
            f"Voice cloned successfully.\nVoice ID: {voice_id}",
            "Success",
            wx.OK | wx.ICON_INFORMATION,
        )

    def _on_error(self, message: str) -> None:
        self._set_status(f"Error: {message}")
        self.log.error("Voice cloning failed: %s", message)
        self.clone_btn.Enable()
        wx.MessageBox(f"Cloning failed:\n{message}", "Error", wx.OK | wx.ICON_ERROR)
