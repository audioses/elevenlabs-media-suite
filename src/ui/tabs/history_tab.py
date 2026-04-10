"""History tab - browse and download past generations."""

from __future__ import annotations

import os
import typing

import wx

from api import history as history_api
from config import logger as app_logger
from config import storage
from ui.audio_player import play_file


class HistoryPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.history")
        self.items: typing.List[typing.Dict[str, typing.Any]] = []
        self.current_audio_path: typing.Optional[str] = None
        self._build_ui()
        wx.CallAfter(self.refresh)

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Generation History", name="historyHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        toolbar = wx.BoxSizer(wx.HORIZONTAL)
        refresh_btn = wx.Button(self, label="&Refresh", name="historyRefreshButton")
        refresh_btn.Bind(wx.EVT_BUTTON, lambda e: self.refresh())
        toolbar.Add(refresh_btn, flag=wx.RIGHT, border=8)

        self.play_btn = wx.Button(self, label="&Play", name="historyPlayButton")
        self.play_btn.Bind(wx.EVT_BUTTON, self.on_play)
        self.play_btn.Disable()
        toolbar.Add(self.play_btn, flag=wx.RIGHT, border=8)

        self.save_btn = wx.Button(self, label="&Save...", name="historySaveButton")
        self.save_btn.Bind(wx.EVT_BUTTON, self.on_save)
        self.save_btn.Disable()
        toolbar.Add(self.save_btn, flag=wx.RIGHT, border=8)

        self.delete_btn = wx.Button(self, label="&Delete", name="historyDeleteButton")
        self.delete_btn.Bind(wx.EVT_BUTTON, self.on_delete)
        self.delete_btn.Disable()
        toolbar.Add(self.delete_btn)
        vbox.Add(toolbar, flag=wx.ALL, border=10)

        vbox.Add(
            wx.StaticText(self, label="&Items:", name="historyListLabel"),
            flag=wx.LEFT,
            border=10,
        )
        self.item_list = wx.ListBox(self, choices=[], name="historyList")
        self.item_list.Bind(wx.EVT_LISTBOX, self.on_select)
        vbox.Add(self.item_list, proportion=1, flag=wx.EXPAND | wx.ALL, border=10)

        self.status_text = wx.StaticText(self, label="", name="historyStatus")
        vbox.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=10)

        self.SetSizer(vbox)

    def _set_status(self, msg: str) -> None:
        wx.CallAfter(self.status_text.SetLabel, msg)

    def refresh(self) -> None:
        self._set_status("Loading history...")

        def job() -> typing.Any:
            try:
                return {"result": history_api.list_history(self.client)}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._set_status, f"Error: {result['error']}")
                return
            wx.CallAfter(self._on_loaded, result.get("result", {}))

        self.job_queue.submit(job, callback=done)

    def _on_loaded(self, result: typing.Dict[str, typing.Any]) -> None:
        self.items = result.get("items", [])
        self.item_list.Clear()
        for item in self.items:
            date = item.get("date_unix", "")
            text = (item.get("text") or "").replace("\n", " ")
            if len(text) > 80:
                text = text[:80] + "..."
            voice = item.get("voice_name", "") or ""
            self.item_list.Append(f"{date} | {voice} | {text}")
        self._set_status(f"Loaded {len(self.items)} items")

    def _selected_item(self) -> typing.Optional[typing.Dict[str, typing.Any]]:
        idx = self.item_list.GetSelection()
        if idx == wx.NOT_FOUND or idx >= len(self.items):
            return None
        return self.items[idx]

    def on_select(self, event: wx.Event) -> None:
        if self._selected_item() is None:
            self.play_btn.Disable()
            self.save_btn.Disable()
            self.delete_btn.Disable()
            return
        self.play_btn.Enable()
        self.save_btn.Enable()
        self.delete_btn.Enable()

    def _download_selected(self) -> typing.Optional[str]:
        item = self._selected_item()
        if not item:
            return None
        hid = item.get("history_item_id")
        if not hid:
            return None
        try:
            data = history_api.download_item(self.client, hid)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Download failed: {exc}")
            return None
        path = storage.create_asset_file(
            "voices", suffix=".mp3", prefix="elevenlabs_history_"
        )
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def on_play(self, event: wx.Event) -> None:
        self._set_status("Downloading for playback...")

        def job() -> typing.Any:
            return {"path": self._download_selected()}

        def done(job_obj: typing.Any) -> None:
            path = (job_obj.result or {}).get("path")
            if not path:
                return
            self.current_audio_path = path
            try:
                play_file(path)
                wx.CallAfter(self._set_status, f"Playing {os.path.basename(path)}")
            except Exception as exc:  # noqa: BLE001
                wx.CallAfter(self._set_status, f"Playback failed: {exc}")

        self.job_queue.submit(job, callback=done)

    def on_save(self, event: wx.Event) -> None:
        with wx.FileDialog(
            self,
            "Save history item",
            wildcard="MP3 files (*.mp3)|*.mp3",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            dest = dlg.GetPath()

        def job() -> typing.Any:
            path = self._download_selected()
            if not path:
                return {"error": "download failed"}
            try:
                with open(path, "rb") as src, open(dest, "wb") as dst:
                    dst.write(src.read())
                return {"ok": dest}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._set_status, f"Save failed: {result['error']}")
            else:
                wx.CallAfter(self._set_status, f"Saved to {result['ok']}")

        self.job_queue.submit(job, callback=done)

    def on_delete(self, event: wx.Event) -> None:
        item = self._selected_item()
        if not item:
            return
        hid = item.get("history_item_id")
        if not hid:
            return
        if (
            wx.MessageBox(
                f"Delete history item {hid}? This cannot be undone.",
                "Confirm delete",
                wx.YES_NO | wx.ICON_QUESTION,
            )
            != wx.YES
        ):
            return

        def job() -> typing.Any:
            try:
                history_api.delete_item(self.client, hid)
                return {"ok": True}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._set_status, f"Delete failed: {result['error']}")
            else:
                wx.CallAfter(self._set_status, "Deleted")
                wx.CallAfter(self.refresh)

        self.job_queue.submit(job, callback=done)
