"""Settings dialog: manage API key and show account info."""

from __future__ import annotations

import threading
import typing

import wx

from api import user as user_api
from api.client import ElevenLabsClient
from config import logger as app_logger
from config import storage

log = app_logger.get_logger("ui.settings")


class SettingsDialog(wx.Dialog):
    def __init__(self, parent: wx.Window) -> None:
        super().__init__(parent, title="Settings", size=(480, 360))
        self._build_ui()
        self._refresh_account_info()

    def _build_ui(self) -> None:
        panel = wx.Panel(self)
        panel.SetName("settingsPanel")
        vbox = wx.BoxSizer(wx.VERTICAL)

        # ---- API key row ------------------------------------------------
        key_row = wx.BoxSizer(wx.HORIZONTAL)
        key_row.Add(
            wx.StaticText(panel, label="&API key:", name="apiKeyLabel"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=8,
        )
        self.api_input = wx.TextCtrl(panel, style=wx.TE_PASSWORD, name="apiKeyInput")
        self.api_input.SetToolTip("Your ElevenLabs xi-api-key")
        existing = storage.load_api_key()
        if existing:
            self.api_input.SetValue(existing)
        key_row.Add(self.api_input, proportion=1)
        vbox.Add(key_row, flag=wx.EXPAND | wx.ALL, border=10)

        # ---- Account info ------------------------------------------------
        info_label = wx.StaticText(panel, label="Account:", name="accountInfoLabel")
        info_label.SetFont(
            wx.Font(10, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(info_label, flag=wx.LEFT | wx.TOP, border=10)

        self.info_ctrl = wx.TextCtrl(
            panel,
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            size=(-1, 140),
            name="accountInfoOutput",
        )
        self.info_ctrl.SetValue("Loading account info...")
        vbox.Add(self.info_ctrl, flag=wx.EXPAND | wx.ALL, border=10)

        # ---- Buttons -----------------------------------------------------
        btn_row = wx.BoxSizer(wx.HORIZONTAL)

        save_btn = wx.Button(panel, label="&Save", name="settingsSaveButton")
        save_btn.Bind(wx.EVT_BUTTON, self.on_save)
        btn_row.Add(save_btn)

        clear_btn = wx.Button(panel, label="&Clear", name="settingsClearButton")
        clear_btn.Bind(wx.EVT_BUTTON, self.on_clear)
        btn_row.Add(clear_btn, flag=wx.LEFT, border=6)

        test_btn = wx.Button(panel, label="&Test connection", name="settingsTestButton")
        test_btn.Bind(wx.EVT_BUTTON, lambda e: self._refresh_account_info(force=True))
        btn_row.Add(test_btn, flag=wx.LEFT, border=6)

        btn_row.AddStretchSpacer()

        cancel_btn = wx.Button(panel, id=wx.ID_CANCEL, label="Cancel", name="settingsCancelButton")
        btn_row.Add(cancel_btn, flag=wx.LEFT, border=6)

        vbox.Add(btn_row, flag=wx.EXPAND | wx.ALL, border=10)
        panel.SetSizer(vbox)

    # ------------------------------------------------------------------
    def on_save(self, event: wx.Event) -> None:
        key = self.api_input.GetValue().strip()
        if not key:
            wx.MessageBox("API key cannot be empty", "Validation", wx.OK | wx.ICON_WARNING)
            return
        try:
            storage.save_api_key(key)
        except Exception as exc:  # noqa: BLE001
            log.exception("Save API key failed: %s", exc)
            wx.MessageBox(f"Could not save API key: {exc}", "Error", wx.OK | wx.ICON_ERROR)
            return
        self.EndModal(wx.ID_OK)

    def on_clear(self, event: wx.Event) -> None:
        storage.clear_api_key()
        self.api_input.SetValue("")
        self.info_ctrl.SetValue("API key cleared.")

    def _refresh_account_info(self, force: bool = False) -> None:
        key = self.api_input.GetValue().strip()
        if not key:
            self.info_ctrl.SetValue("Enter an API key to see account info.")
            return

        self.info_ctrl.SetValue("Loading account info...")

        def worker() -> None:
            text = "(no data)"
            try:
                client = ElevenLabsClient(key)
                user = user_api.get_user(client)
                sub = user_api.get_subscription(client)
                lines = []
                email = user.get("email") or user.get("first_name") or "(unknown)"
                tier = sub.get("tier") or sub.get("subscription", {}).get("tier", "unknown") if isinstance(sub, dict) else "unknown"
                chars_used = sub.get("character_count")
                chars_limit = sub.get("character_limit")
                lines.append(f"User: {email}")
                lines.append(f"Tier: {tier}")
                if chars_used is not None and chars_limit:
                    pct = (chars_used / chars_limit * 100.0) if chars_limit else 0.0
                    lines.append(f"Characters: {chars_used:,} / {chars_limit:,} ({pct:.1f}%)")
                reset = sub.get("next_character_count_reset_unix")
                if reset:
                    lines.append(f"Reset at: {reset}")
                voice_limit = sub.get("voice_limit")
                if voice_limit is not None:
                    lines.append(f"Voice slots: {sub.get('voice_count', '?')} / {voice_limit}")
                text = "\n".join(lines)
            except Exception as exc:  # noqa: BLE001
                text = f"Could not load account info: {exc}"

            wx.CallAfter(self.info_ctrl.SetValue, text)

        threading.Thread(target=worker, daemon=True, name="settings-account").start()
