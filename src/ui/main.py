"""ElevenLabs Desktop - main application window.

Accessibility notes
-------------------
- Every StaticText label is paired with an input via a shared name prefix
  (``...Label`` / ``...Input``) so screen readers can announce them.
- The feature combobox is the **single** navigation control. Users pick
  a feature from the combobox and the matching panel is shown in a
  :class:`wx.Simplebook` (same API as Notebook, but WITHOUT a tab strip
  so there is only one way to navigate — eliminating the "shows both
  tabs AND combobox" confusion that the old notebook layout caused).
- Focus never jumps into the swapped-in panel automatically; the user
  must ``Tab`` into it intentionally.
- All buttons expose an ``accessible_name`` via ``wx.Button.SetName`` and
  have ``Alt+<letter>`` accelerators where useful.
"""

from __future__ import annotations

import os
import sys
import typing

import wx

# Ensure src root is on path when launched directly.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.client import ElevenLabsClient  # noqa: E402
from config import logger as app_logger  # noqa: E402
from config import storage  # noqa: E402
from ui.audio_player import stop_all  # noqa: E402
from ui.tabs.dialogue_tab import DialoguePanel  # noqa: E402
from ui.tabs.dubbing_tab import DubbingPanel  # noqa: E402
from ui.tabs.forced_alignment_tab import ForcedAlignmentPanel  # noqa: E402
from ui.tabs.history_tab import HistoryPanel  # noqa: E402
from ui.tabs.music_tab import MusicPanel  # noqa: E402
from ui.tabs.pronunciation_tab import PronunciationPanel  # noqa: E402
from ui.tabs.sfx_tab import SfxPanel  # noqa: E402
from ui.tabs.speech_to_text_tab import SpeechToTextPanel  # noqa: E402
from ui.tabs.tts_tab import TtsPanel  # noqa: E402
from ui.tabs.voice_changer_tab import VoiceChangerPanel  # noqa: E402
from ui.tabs.voice_cloning_tab import VoiceCloningPanel  # noqa: E402
from ui.tabs.voice_design_tab import VoiceDesignPanel  # noqa: E402
from ui.tabs.voice_isolation_tab import VoiceIsolationPanel  # noqa: E402
from ui.tabs.voice_library_tab import VoiceLibraryPanel  # noqa: E402
from ui.windows import SettingsDialog  # noqa: E402
from workers.job_queue import JobQueue  # noqa: E402

APP_TITLE = "ElevenLabs Media Suite"
APP_VERSION = "1.2.0"


# Feature registry: key -> (display name, panel class, uses_client flag)
FEATURES: typing.List[typing.Tuple[str, str, typing.Any, bool]] = [
    ("tts", "Text to Speech", TtsPanel, False),
    ("dialogue", "Text to Dialogue (v3)", DialoguePanel, True),
    ("sfx", "Sound Effects", SfxPanel, False),
    ("music", "Music", MusicPanel, False),
    ("voice_library", "Voice Discovery", VoiceLibraryPanel, True),
    ("voice_design", "Voice Design", VoiceDesignPanel, True),
    ("voice_cloning", "Voice Cloning", VoiceCloningPanel, True),
    ("voice_changer", "Voice Changer", VoiceChangerPanel, False),
    ("voice_isolation", "Voice Isolation", VoiceIsolationPanel, True),
    ("stt", "Speech to Text", SpeechToTextPanel, False),
    ("dubbing", "Dubbing", DubbingPanel, True),
    ("alignment", "Forced Alignment", ForcedAlignmentPanel, True),
    ("pronunciation", "Pronunciation Dictionaries", PronunciationPanel, True),
    ("history", "History", HistoryPanel, True),
]


class MainWindow(wx.Frame):
    def __init__(self) -> None:
        super().__init__(None, title=f"{APP_TITLE} v{APP_VERSION}", size=(1100, 780))
        self.log = app_logger.get_logger("ui.main")

        self.job_queue = JobQueue(max_workers=4)
        self.tabs: typing.Dict[str, wx.Panel] = {}
        self._shared_client: typing.Optional[ElevenLabsClient] = None

        self._build_ui()
        self._install_accelerators()
        self.update_api_status()

        self.Bind(wx.EVT_CLOSE, self.on_close)
        self.CentreOnScreen()
        self.Show()

        # Open default feature without stealing focus away from the combobox.
        self._open_feature("tts")
        self.combo.SetFocus()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        panel = wx.Panel(self)
        panel.SetName("mainPanel")
        root = wx.BoxSizer(wx.VERTICAL)

        # ---- Top toolbar -------------------------------------------------
        top = wx.BoxSizer(wx.HORIZONTAL)

        self.settings_btn = wx.Button(panel, label="&Settings", name="settingsButton")
        self.settings_btn.SetToolTip("Configure API key and account settings (Alt+S)")
        self.settings_btn.Bind(wx.EVT_BUTTON, self.on_settings)
        top.Add(self.settings_btn, flag=wx.RIGHT, border=8)

        self.api_status = wx.StaticText(panel, label="API: unknown", name="apiStatus")
        top.Add(self.api_status, flag=wx.ALIGN_CENTER_VERTICAL)

        top.AddStretchSpacer()

        feature_label = wx.StaticText(panel, label="&Feature:", name="featureLabel")
        top.Add(feature_label, flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)

        display_names = [name for _, name, _, _ in FEATURES]
        self.combo = wx.ComboBox(
            panel,
            choices=display_names,
            style=wx.CB_READONLY,
            name="featureCombo",
            size=(260, -1),
        )
        self.combo.SetToolTip("Select an ElevenLabs feature (Alt+F)")
        self.combo.SetSelection(0)
        self.combo.Bind(wx.EVT_COMBOBOX, self.on_feature_select)
        top.Add(self.combo, flag=wx.ALIGN_CENTER_VERTICAL)

        root.Add(top, flag=wx.EXPAND | wx.ALL, border=8)

        # ---- Simplebook (no visible tab strip) --------------------------
        # Using Simplebook means the ONLY way to switch features is the
        # combobox above. This fixes the "shows a combobox AND a tab bar"
        # flakiness where users could switch features two different ways
        # and accidentally leave stale tabs lying around.
        self.book = wx.Simplebook(panel, name="mainBook")
        root.Add(self.book, proportion=1, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=8)

        # ---- Bottom log pane --------------------------------------------
        log_label = wx.StaticText(panel, label="Activity log:", name="logLabel")
        root.Add(log_label, flag=wx.LEFT | wx.TOP, border=8)

        self.log_ctrl = wx.TextCtrl(
            panel,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP,
            size=(-1, 140),
            name="logOutput",
        )
        self.log_ctrl.SetToolTip("Application activity log")
        root.Add(self.log_ctrl, flag=wx.EXPAND | wx.ALL, border=8)

        panel.SetSizer(root)
        self._root_panel = panel

        # Wire the UI log bridge so all logger.info/warning calls appear here.
        self._log_bridge = app_logger.UILogBridge(self.log_ctrl)
        self._log_bridge.attach()
        self.log.info("%s v%s started", APP_TITLE, APP_VERSION)

    def _install_accelerators(self) -> None:
        accel_entries = [
            (wx.ACCEL_ALT, ord("S"), self.settings_btn.GetId()),
            (wx.ACCEL_ALT, ord("F"), self.combo.GetId()),
            (wx.ACCEL_CTRL, ord("Q"), wx.ID_EXIT),
        ]
        table = wx.AcceleratorTable(accel_entries)
        self.SetAcceleratorTable(table)
        self.Bind(wx.EVT_MENU, lambda e: self.Close(), id=wx.ID_EXIT)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------
    def update_api_status(self) -> None:
        api_key = storage.load_api_key()
        label = "API: set" if api_key else "API: not set (open Settings)"
        self.api_status.SetLabel(label)
        self._root_panel.Layout()

    def on_settings(self, event: wx.Event) -> None:
        dlg = SettingsDialog(self)
        try:
            if dlg.ShowModal() == wx.ID_OK:
                self._shared_client = None  # force refresh
                self.update_api_status()
                self.log.info("API key updated via Settings")
        finally:
            dlg.Destroy()

    def on_feature_select(self, event: wx.Event) -> None:
        idx = self.combo.GetSelection()
        if idx == wx.NOT_FOUND:
            return
        key = FEATURES[idx][0]
        self._open_feature(key)
        # Critical: keep focus on the combobox so screen readers don't
        # jump into a text field.
        self.combo.SetFocus()

    # ------------------------------------------------------------------
    # Tab management
    # ------------------------------------------------------------------
    def _get_client(self) -> ElevenLabsClient:
        if self._shared_client is None:
            api_key = storage.load_api_key() or ""
            self._shared_client = ElevenLabsClient(api_key)
        return self._shared_client

    def _page_index(self, panel: wx.Window) -> int:
        for i in range(self.book.GetPageCount()):
            if self.book.GetPage(i) is panel:
                return i
        return -1

    def _open_feature(self, key: str) -> None:
        # Already instantiated? Just swap to it.
        if key in self.tabs:
            idx = self._page_index(self.tabs[key])
            if idx >= 0:
                self.book.ChangeSelection(idx)
                self._sync_combo_to_feature(key)
                return

        panel_cls: typing.Any = None
        title: str = ""
        uses_client: bool = False
        for k, name, cls, needs_client in FEATURES:
            if k == key:
                panel_cls = cls
                title = name
                uses_client = needs_client
                break
        if panel_cls is None:
            self.log.warning("Unknown feature key: %s", key)
            return

        try:
            if uses_client:
                panel = panel_cls(self.book, self._get_client(), self.job_queue)
            else:
                panel = panel_cls(self.book, self.job_queue, self._legacy_logger)
        except Exception as exc:  # noqa: BLE001
            self.log.exception("Failed to create '%s' panel: %s", title, exc)
            wx.MessageBox(
                f"Could not open {title}: {exc}",
                "Tab Error",
                wx.OK | wx.ICON_ERROR,
            )
            return

        self.tabs[key] = panel
        self.book.AddPage(panel, title, select=False)
        new_idx = self.book.GetPageCount() - 1
        if new_idx >= 0:
            self.book.ChangeSelection(new_idx)
        self._sync_combo_to_feature(key)
        self.log.info("Opened feature: %s", title)

    def _sync_combo_to_feature(self, key: str) -> None:
        for idx, (k, _n, _c, _u) in enumerate(FEATURES):
            if k == key:
                if self.combo.GetSelection() != idx:
                    self.combo.SetSelection(idx)
                return

    def _legacy_logger(self, message: str) -> None:
        self.log.info("%s", message)

    # ------------------------------------------------------------------
    # Cross-tab voice routing (Voice Library → TTS / Dialogue)
    # ------------------------------------------------------------------
    def use_voice(self, target: str, voice_id: str, voice_name: str = "") -> None:
        """Route a voice picked in the Voice Library to another tab.

        Called by :class:`VoiceLibraryPanel` when the user clicks
        "Use in TTS" / "Use in Dialogue".
        """
        target_key = {"tts": "tts", "dialogue": "dialogue"}.get(target)
        if target_key is None:
            self.log.warning("use_voice: unknown target %s", target)
            return
        self._open_feature(target_key)
        panel = self.tabs.get(target_key)
        if panel is None:
            return
        handler = getattr(panel, "use_voice", None)
        if callable(handler):
            try:
                handler(voice_id, voice_name)
                self.log.info("Routed voice '%s' → %s", voice_name or voice_id, target_key)
            except Exception as exc:  # noqa: BLE001
                self.log.exception("use_voice handler failed: %s", exc)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def on_close(self, event: wx.CloseEvent) -> None:
        try:
            stop_all()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.job_queue.shutdown(wait=False)
        except Exception:  # noqa: BLE001
            pass
        event.Skip()


def main() -> None:
    app_logger.configure()
    app = wx.App(False)
    MainWindow()
    app.MainLoop()


if __name__ == "__main__":
    main()
