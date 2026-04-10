"""Pronunciation Dictionaries tab - list and create dictionaries."""

from __future__ import annotations

import os
import typing

import wx

from api import pronunciation
from config import logger as app_logger


class PronunciationPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.pronunciation")
        self.dictionaries: typing.List[typing.Dict[str, typing.Any]] = []
        self._build_ui()
        wx.CallAfter(self.refresh)

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Pronunciation Dictionaries", name="pronunciationHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        vbox.Add(
            wx.StaticText(self, label="Existing &dictionaries:", name="pronunciationListLabel"),
            flag=wx.LEFT,
            border=10,
        )
        self.dict_list = wx.ListBox(self, choices=[], size=(-1, 140), name="pronunciationList")
        vbox.Add(self.dict_list, flag=wx.EXPAND | wx.ALL, border=10)

        refresh_btn = wx.Button(self, label="&Refresh", name="pronunciationRefreshButton")
        refresh_btn.Bind(wx.EVT_BUTTON, lambda e: self.refresh())
        vbox.Add(refresh_btn, flag=wx.LEFT, border=10)

        sep = wx.StaticLine(self)
        vbox.Add(sep, flag=wx.EXPAND | wx.ALL, border=10)

        vbox.Add(
            wx.StaticText(self, label="Create a new dictionary:", name="pronunciationCreateHeader"),
            flag=wx.LEFT,
            border=10,
        )

        name_row = wx.BoxSizer(wx.HORIZONTAL)
        name_row.Add(
            wx.StaticText(self, label="&Name:", name="pronunciationNameLabel"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.name_ctrl = wx.TextCtrl(self, name="pronunciationNameInput")
        name_row.Add(self.name_ctrl, proportion=1, flag=wx.EXPAND)
        vbox.Add(name_row, flag=wx.EXPAND | wx.ALL, border=10)

        vbox.Add(
            wx.StaticText(
                self,
                label="&Rules (one per line, format: word=alias):",
                name="pronunciationRulesLabel",
            ),
            flag=wx.LEFT,
            border=10,
        )
        self.rules_ctrl = wx.TextCtrl(
            self, style=wx.TE_MULTILINE, size=(-1, 120), name="pronunciationRulesInput"
        )
        self.rules_ctrl.SetHint("tomato=toe-may-toe\nGIF=jif")
        vbox.Add(self.rules_ctrl, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        create_row = wx.BoxSizer(wx.HORIZONTAL)
        self.create_btn = wx.Button(self, label="&Create", name="pronunciationCreateButton")
        self.create_btn.Bind(wx.EVT_BUTTON, self.on_create)
        create_row.Add(self.create_btn, flag=wx.RIGHT, border=8)

        self.import_btn = wx.Button(self, label="&Import PLS file...", name="pronunciationImportButton")
        self.import_btn.Bind(wx.EVT_BUTTON, self.on_import_file)
        create_row.Add(self.import_btn)
        vbox.Add(create_row, flag=wx.ALL, border=10)

        self.status_text = wx.StaticText(self, label="", name="pronunciationStatus")
        vbox.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=10)

        self.SetSizer(vbox)

    def _set_status(self, msg: str) -> None:
        wx.CallAfter(self.status_text.SetLabel, msg)

    def refresh(self) -> None:
        self._set_status("Loading dictionaries...")

        def job() -> typing.Any:
            try:
                return {"items": pronunciation.list_dictionaries(self.client)}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._set_status, f"Error: {result['error']}")
                return
            wx.CallAfter(self._on_list_loaded, result.get("items") or [])

        self.job_queue.submit(job, callback=done)

    def _on_list_loaded(self, items: typing.List[typing.Dict[str, typing.Any]]) -> None:
        self.dictionaries = items
        self.dict_list.Clear()
        for item in items:
            name = item.get("name", "unknown")
            did = item.get("id") or item.get("pronunciation_dictionary_id") or "?"
            self.dict_list.Append(f"{name} ({did})")
        self._set_status(f"Loaded {len(items)} dictionaries")

    def on_create(self, event: wx.Event) -> None:
        name = self.name_ctrl.GetValue().strip()
        if not name:
            wx.MessageBox("Please enter a name.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        rules: typing.List[typing.Dict[str, typing.Any]] = []
        for line in self.rules_ctrl.GetValue().splitlines():
            line = line.strip()
            if not line or "=" not in line:
                continue
            word, _, alias = line.partition("=")
            rules.append({"string_to_replace": word.strip(), "alias": alias.strip()})

        if not rules:
            wx.MessageBox(
                "Please enter at least one rule in the form 'word=alias'.",
                "Validation",
                wx.OK | wx.ICON_WARNING,
            )
            return

        self.create_btn.Disable()
        self._set_status("Creating dictionary...")

        def job() -> typing.Any:
            try:
                return {"created": pronunciation.create_from_rules(self.client, name, rules)}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            wx.CallAfter(self.create_btn.Enable)
            if "error" in result:
                wx.CallAfter(self._set_status, f"Error: {result['error']}")
                return
            wx.CallAfter(self._set_status, "Dictionary created.")
            wx.CallAfter(self.refresh)

        self.job_queue.submit(job, callback=done)

    def on_import_file(self, event: wx.Event) -> None:
        with wx.FileDialog(
            self,
            "Select PLS file",
            wildcard="PLS files (*.pls;*.xml)|*.pls;*.xml",
            style=wx.FD_OPEN,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            path = dlg.GetPath()

        name = self.name_ctrl.GetValue().strip() or os.path.basename(path)
        self.import_btn.Disable()
        self._set_status(f"Importing {os.path.basename(path)}...")

        def job() -> typing.Any:
            try:
                return {"created": pronunciation.create_from_file(self.client, name, path)}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            wx.CallAfter(self.import_btn.Enable)
            if "error" in result:
                wx.CallAfter(self._set_status, f"Error: {result['error']}")
                return
            wx.CallAfter(self._set_status, "Dictionary imported.")
            wx.CallAfter(self.refresh)

        self.job_queue.submit(job, callback=done)
