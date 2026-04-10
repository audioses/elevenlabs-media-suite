"""Forced Alignment tab - align audio against a transcript."""

from __future__ import annotations

import json
import os
import typing

import wx

from api import forced_alignment
from config import logger as app_logger


class ForcedAlignmentPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.forced_alignment")
        self.latest_alignment: typing.Optional[typing.Dict[str, typing.Any]] = None
        self._build_ui()

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Forced Alignment", name="alignmentHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        file_row = wx.BoxSizer(wx.HORIZONTAL)
        file_row.Add(
            wx.StaticText(self, label="&Audio file:", name="alignmentFileLabel"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.file_picker = wx.FilePickerCtrl(
            self,
            message="Select audio",
            wildcard="Audio files (*.mp3;*.wav;*.m4a;*.flac)|*.mp3;*.wav;*.m4a;*.flac",
            name="alignmentFilePicker",
        )
        file_row.Add(self.file_picker, proportion=1, flag=wx.EXPAND)
        vbox.Add(file_row, flag=wx.EXPAND | wx.ALL, border=10)

        vbox.Add(
            wx.StaticText(self, label="&Transcript:", name="alignmentTranscriptLabel"),
            flag=wx.LEFT | wx.TOP,
            border=10,
        )
        self.transcript_ctrl = wx.TextCtrl(
            self, style=wx.TE_MULTILINE, size=(-1, 120), name="alignmentTranscriptInput"
        )
        vbox.Add(self.transcript_ctrl, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.align_btn = wx.Button(self, label="A&lign", name="alignmentAlignButton")
        self.align_btn.Bind(wx.EVT_BUTTON, self.on_align)
        btn_row.Add(self.align_btn, flag=wx.RIGHT, border=8)

        self.export_btn = wx.Button(self, label="Export &SRT...", name="alignmentExportButton")
        self.export_btn.Bind(wx.EVT_BUTTON, self.on_export_srt)
        self.export_btn.Disable()
        btn_row.Add(self.export_btn)
        vbox.Add(btn_row, flag=wx.ALL, border=10)

        vbox.Add(
            wx.StaticText(self, label="Alignment &result:", name="alignmentResultLabel"),
            flag=wx.LEFT,
            border=10,
        )
        self.result_ctrl = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            size=(-1, 200),
            name="alignmentResultOutput",
        )
        vbox.Add(self.result_ctrl, proportion=1, flag=wx.EXPAND | wx.ALL, border=10)

        self.SetSizer(vbox)

    def on_align(self, event: wx.Event) -> None:
        audio_path = self.file_picker.GetPath()
        text = self.transcript_ctrl.GetValue().strip()
        if not audio_path or not os.path.exists(audio_path):
            wx.MessageBox("Please select a valid audio file.", "Validation", wx.OK | wx.ICON_WARNING)
            return
        if not text:
            wx.MessageBox("Please enter a transcript.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        self.align_btn.Disable()
        self.result_ctrl.SetValue("Aligning...")
        self.log.info("Forced alignment started: %s", audio_path)

        def job() -> typing.Any:
            try:
                return {"alignment": forced_alignment.align(self.client, audio_path, text)}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._on_error, result["error"])
                return
            wx.CallAfter(self._on_success, result.get("alignment") or {})

        self.job_queue.submit(job, callback=done)

    def _on_success(self, alignment: typing.Dict[str, typing.Any]) -> None:
        self.latest_alignment = alignment
        try:
            pretty = json.dumps(alignment, indent=2, default=str)
        except Exception:  # noqa: BLE001
            pretty = str(alignment)
        self.result_ctrl.SetValue(pretty)
        self.align_btn.Enable()
        self.export_btn.Enable()
        self.log.info("Forced alignment finished")

    def _on_error(self, message: str) -> None:
        self.result_ctrl.SetValue(f"Error: {message}")
        self.align_btn.Enable()
        wx.MessageBox(f"Forced alignment failed:\n{message}", "Error", wx.OK | wx.ICON_ERROR)

    def on_export_srt(self, event: wx.Event) -> None:
        if not self.latest_alignment:
            return
        srt = forced_alignment.to_srt(self.latest_alignment)
        if not srt:
            wx.MessageBox("No word data available for SRT export.", "Export", wx.OK | wx.ICON_WARNING)
            return
        with wx.FileDialog(
            self,
            "Export SRT",
            wildcard="SRT files (*.srt)|*.srt",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            path = dlg.GetPath()
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(srt)
                self.log.info("SRT exported to %s", path)
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(f"Export failed: {exc}", "Error", wx.OK | wx.ICON_ERROR)
