"""Dubbing tab - translate audio/video into another language."""

from __future__ import annotations

import os
import typing

import wx

from api import dubbing
from config import logger as app_logger
from config import storage


LANGUAGES = [
    ("en", "English"),
    ("es", "Spanish"),
    ("fr", "French"),
    ("de", "German"),
    ("it", "Italian"),
    ("pt", "Portuguese"),
    ("pl", "Polish"),
    ("hi", "Hindi"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("zh", "Chinese"),
    ("ar", "Arabic"),
    ("ru", "Russian"),
    ("nl", "Dutch"),
    ("tr", "Turkish"),
]


class DubbingPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.dubbing")
        self.dubbing_id: typing.Optional[str] = None
        self._build_ui()

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Dubbing Studio", name="dubbingHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        file_row = wx.BoxSizer(wx.HORIZONTAL)
        file_row.Add(
            wx.StaticText(self, label="&Source file:", name="dubbingSourceLabel"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.file_picker = wx.FilePickerCtrl(
            self,
            message="Select video or audio file",
            wildcard="Media files (*.mp4;*.mov;*.mkv;*.webm;*.mp3;*.wav;*.m4a)|"
            "*.mp4;*.mov;*.mkv;*.webm;*.mp3;*.wav;*.m4a",
            name="dubbingSourcePicker",
        )
        file_row.Add(self.file_picker, proportion=1, flag=wx.EXPAND)
        vbox.Add(file_row, flag=wx.EXPAND | wx.ALL, border=10)

        lang_row = wx.BoxSizer(wx.HORIZONTAL)
        lang_row.Add(
            wx.StaticText(self, label="&Target:", name="dubbingTargetLabel"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.target_lang = wx.ComboBox(
            self,
            choices=[f"{name} ({code})" for code, name in LANGUAGES],
            style=wx.CB_READONLY,
            name="dubbingTargetSelect",
        )
        self.target_lang.SetSelection(0)
        lang_row.Add(self.target_lang, flag=wx.RIGHT, border=16)

        lang_row.Add(
            wx.StaticText(self, label="S&ource:", name="dubbingSourceLangLabel"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.source_lang = wx.ComboBox(
            self,
            choices=["auto"] + [f"{name} ({code})" for code, name in LANGUAGES],
            style=wx.CB_READONLY,
            name="dubbingSourceLangSelect",
        )
        self.source_lang.SetSelection(0)
        lang_row.Add(self.source_lang)
        vbox.Add(lang_row, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, border=10)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.start_btn = wx.Button(self, label="&Start Dubbing", name="dubbingStartButton")
        self.start_btn.Bind(wx.EVT_BUTTON, self.on_start)
        btn_row.Add(self.start_btn, flag=wx.RIGHT, border=8)

        self.check_btn = wx.Button(self, label="&Check Status", name="dubbingCheckButton")
        self.check_btn.Bind(wx.EVT_BUTTON, self.on_check_status)
        self.check_btn.Disable()
        btn_row.Add(self.check_btn, flag=wx.RIGHT, border=8)

        self.download_btn = wx.Button(self, label="&Download Result", name="dubbingDownloadButton")
        self.download_btn.Bind(wx.EVT_BUTTON, self.on_download)
        self.download_btn.Disable()
        btn_row.Add(self.download_btn)
        vbox.Add(btn_row, flag=wx.ALL, border=10)

        self.status_text = wx.StaticText(self, label="Ready.", name="dubbingStatus")
        vbox.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=10)

        self.SetSizer(vbox)

    @staticmethod
    def _code_from_label(label: str) -> typing.Optional[str]:
        if not label or label == "auto":
            return None
        if "(" in label and label.endswith(")"):
            return label.split("(")[-1].rstrip(")").strip()
        return label

    def _set_status(self, msg: str) -> None:
        wx.CallAfter(self.status_text.SetLabel, msg)

    def on_start(self, event: wx.Event) -> None:
        path = self.file_picker.GetPath()
        if not path or not os.path.exists(path):
            wx.MessageBox("Please select a valid file.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        target = self._code_from_label(self.target_lang.GetValue())
        source = self._code_from_label(self.source_lang.GetValue())

        if not target:
            wx.MessageBox("Please select a target language.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        self.start_btn.Disable()
        self._set_status(f"Starting dub {os.path.basename(path)} -> {target}")
        self.log.info("Dubbing started: %s -> %s", path, target)

        def job() -> typing.Any:
            try:
                dub_id = dubbing.dub_video(self.client, path, target, source)
                return {"id": dub_id}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._on_error, result["error"])
                return
            wx.CallAfter(self._on_start_success, result.get("id"))

        self.job_queue.submit(job, callback=done)

    def _on_start_success(self, dub_id: typing.Optional[str]) -> None:
        self.dubbing_id = dub_id
        self._set_status(f"Dubbing queued. ID: {dub_id}")
        self.start_btn.Enable()
        self.check_btn.Enable()

    def on_check_status(self, event: wx.Event) -> None:
        if not self.dubbing_id:
            return
        self._set_status(f"Checking status for {self.dubbing_id}...")

        def job() -> typing.Any:
            try:
                return {"status": dubbing.get_dubbing_status(self.client, self.dubbing_id)}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._on_error, result["error"])
                return
            wx.CallAfter(self._on_status_update, result.get("status", "unknown"))

        self.job_queue.submit(job, callback=done)

    def _on_status_update(self, status: str) -> None:
        self._set_status(f"Status: {status}")
        if status == "dubbed":
            self.download_btn.Enable()

    def on_download(self, event: wx.Event) -> None:
        if not self.dubbing_id:
            return
        target = self._code_from_label(self.target_lang.GetValue())
        if not target:
            return

        with wx.FileDialog(
            self,
            "Save dubbed file",
            wildcard="Media files (*.mp4;*.mp3)|*.mp4;*.mp3",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            save_path = dlg.GetPath()

        self._set_status(f"Downloading to {save_path}...")
        self.download_btn.Disable()

        def job() -> typing.Any:
            try:
                data, _ = dubbing.get_dubbed_file(self.client, self.dubbing_id, target)
                with open(save_path, "wb") as fh:
                    fh.write(data)
                return {"path": save_path}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._on_error, result["error"])
                return
            wx.CallAfter(self._on_download_done, result.get("path"))

        self.job_queue.submit(job, callback=done)

    def _on_download_done(self, path: typing.Optional[str]) -> None:
        self._set_status(f"Saved to {path}")
        self.download_btn.Enable()

    def _on_error(self, message: str) -> None:
        self._set_status(f"Error: {message}")
        self.log.error("Dubbing error: %s", message)
        self.start_btn.Enable()
        if self.dubbing_id:
            self.check_btn.Enable()
        wx.MessageBox(f"Dubbing error:\n{message}", "Error", wx.OK | wx.ICON_ERROR)
