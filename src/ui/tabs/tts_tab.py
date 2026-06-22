"""Text to Speech tab — voice-over focused.

Loads the caller's voice library, uses the latest TTS model by default,
generates assets with meaningful filenames + metadata sidecars, and
exposes a :meth:`use_voice` entry point so the Voice Library tab can
route a discovered voice here.
"""

from __future__ import annotations

import os
import threading
import typing

import wx

from api import tts as tts_api
from api.client import ElevenLabsClient
from api.models import LATEST, selector_choices
from config import logger as app_logger
from config import naming, storage
from ui.audio_player import play_file
from ui.voice_picker import VoicePicker

_FORMAT_MAP = {
    "mp3": ".mp3",
    "mp3_high": ".mp3",
    "wav": ".wav",
    "pcm": ".pcm",
}


class TtsPanel(wx.Panel):
    def __init__(
        self,
        parent: wx.Window,
        job_queue: typing.Any,
        logger: typing.Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self.job_queue = job_queue
        self.logger = logger
        self.log = app_logger.get_logger("ui.tts")
        self.client: ElevenLabsClient | None = None
        self.available_voices: list[dict[str, typing.Any]] = []
        self.latest_audio_path: str | None = None

        self._build_ui()
        self._load_voices_async()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        sizer = wx.BoxSizer(wx.VERTICAL)

        sizer.Add(
            wx.StaticText(
                self, label="&Text to synthesize:", name="ttsTextLabel"
            ),
            flag=wx.LEFT | wx.TOP,
            border=6,
        )
        self.text_ctrl = wx.TextCtrl(
            self, style=wx.TE_MULTILINE, size=(-1, 200), name="ttsTextInput"
        )
        sizer.Add(self.text_ctrl, flag=wx.EXPAND | wx.ALL, border=6)

        row = wx.BoxSizer(wx.HORIZONTAL)
        self.voice_picker = VoicePicker(
            self,
            label="&Voice:",
            name_prefix="ttsVoice",
            combo_size=(220, -1),
        )
        row.Add(self.voice_picker, proportion=1, flag=wx.RIGHT, border=12)

        row.Add(
            wx.StaticText(self, label="&Model:"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=4,
        )
        self.model_choice = wx.ComboBox(
            self,
            choices=selector_choices("tts"),
            style=wx.CB_READONLY,
            name="ttsModelSelect",
        )
        self.model_choice.SetSelection(0)
        row.Add(self.model_choice, flag=wx.RIGHT, border=12)

        row.Add(
            wx.StaticText(self, label="F&ormat:"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=4,
        )
        self.format_choice = wx.ComboBox(
            self,
            choices=["mp3", "mp3_high", "wav", "pcm"],
            style=wx.CB_READONLY,
            name="ttsFormatSelect",
        )
        self.format_choice.SetSelection(0)
        row.Add(self.format_choice)

        sizer.Add(row, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=6)

        # ---- Voice settings sliders ------------------------------------
        settings_box = wx.StaticBoxSizer(wx.StaticBox(self, label="Voice settings"), wx.HORIZONTAL)
        settings_box.Add(wx.StaticText(self, label="Stability:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.stability_slider = wx.Slider(self, value=50, minValue=0, maxValue=100)
        settings_box.Add(self.stability_slider, proportion=1, flag=wx.EXPAND | wx.RIGHT, border=12)
        settings_box.Add(wx.StaticText(self, label="Similarity:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.similarity_slider = wx.Slider(self, value=75, minValue=0, maxValue=100)
        settings_box.Add(self.similarity_slider, proportion=1, flag=wx.EXPAND | wx.RIGHT, border=12)
        settings_box.Add(wx.StaticText(self, label="Style:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.style_slider = wx.Slider(self, value=0, minValue=0, maxValue=100)
        settings_box.Add(self.style_slider, proportion=1, flag=wx.EXPAND)
        sizer.Add(settings_box, flag=wx.EXPAND | wx.ALL, border=6)

        # ---- Advanced options (collapsible) ----------------------------
        self.advanced_pane = wx.CollapsiblePane(
            self, label="Advanced options", style=wx.CP_DEFAULT_STYLE | wx.CP_NO_TLW_RESIZE
        )
        self.advanced_pane.Bind(wx.EVT_COLLAPSIBLEPANE_CHANGED, self._on_advanced_toggle)
        adv_win = self.advanced_pane.GetPane()
        adv_grid = wx.FlexGridSizer(rows=0, cols=4, hgap=8, vgap=6)
        adv_grid.AddGrowableCol(1, 1)
        adv_grid.AddGrowableCol(3, 1)

        def _label(text: str) -> wx.StaticText:
            return wx.StaticText(adv_win, label=text)

        adv_grid.Add(_label("Language code:"), flag=wx.ALIGN_CENTER_VERTICAL)
        self.language_code_ctrl = wx.TextCtrl(adv_win, size=(70, -1), name="ttsLanguageCode")
        self.language_code_ctrl.SetHint("en, es, fr…")
        adv_grid.Add(self.language_code_ctrl, flag=wx.EXPAND)

        adv_grid.Add(_label("Seed:"), flag=wx.ALIGN_CENTER_VERTICAL)
        self.seed_ctrl = wx.TextCtrl(adv_win, size=(100, -1), name="ttsSeed")
        self.seed_ctrl.SetHint("0–4294967295")
        adv_grid.Add(self.seed_ctrl, flag=wx.EXPAND)

        adv_grid.Add(_label("Text normalization:"), flag=wx.ALIGN_CENTER_VERTICAL)
        self.text_norm_choice = wx.ComboBox(
            adv_win,
            choices=["(default)", "auto", "on", "off", "apply_english"],
            style=wx.CB_READONLY,
            name="ttsTextNorm",
        )
        self.text_norm_choice.SetSelection(0)
        adv_grid.Add(self.text_norm_choice, flag=wx.EXPAND)

        adv_grid.Add(_label("Streaming latency:"), flag=wx.ALIGN_CENTER_VERTICAL)
        self.latency_choice = wx.ComboBox(
            adv_win,
            choices=["(default)", "0", "1", "2", "3", "4"],
            style=wx.CB_READONLY,
            name="ttsLatency",
        )
        self.latency_choice.SetSelection(0)
        adv_grid.Add(self.latency_choice, flag=wx.EXPAND)

        adv_grid.Add(_label("Previous text:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_TOP)
        self.prev_text_ctrl = wx.TextCtrl(adv_win, style=wx.TE_MULTILINE, size=(-1, 50), name="ttsPrevText")
        self.prev_text_ctrl.SetToolTip("Text that came before this line (improves prosody continuity)")
        adv_grid.Add(self.prev_text_ctrl, flag=wx.EXPAND)

        adv_grid.Add(_label("Next text:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_TOP)
        self.next_text_ctrl = wx.TextCtrl(adv_win, style=wx.TE_MULTILINE, size=(-1, 50), name="ttsNextText")
        self.next_text_ctrl.SetToolTip("Text that comes after this line")
        adv_grid.Add(self.next_text_ctrl, flag=wx.EXPAND)

        adv_grid.Add(_label("Previous request IDs:"), flag=wx.ALIGN_CENTER_VERTICAL)
        self.prev_ids_ctrl = wx.TextCtrl(adv_win, name="ttsPrevIds")
        self.prev_ids_ctrl.SetHint("comma-separated (max 3)")
        adv_grid.Add(self.prev_ids_ctrl, flag=wx.EXPAND)

        adv_grid.Add(_label("Next request IDs:"), flag=wx.ALIGN_CENTER_VERTICAL)
        self.next_ids_ctrl = wx.TextCtrl(adv_win, name="ttsNextIds")
        self.next_ids_ctrl.SetHint("comma-separated (max 3)")
        adv_grid.Add(self.next_ids_ctrl, flag=wx.EXPAND)

        adv_grid.Add(_label("Pronunciation dicts:"), flag=wx.ALIGN_CENTER_VERTICAL)
        self.pron_dicts_ctrl = wx.TextCtrl(adv_win, name="ttsPronDicts")
        self.pron_dicts_ctrl.SetHint("dict_id:version_id, … (max 3)")
        adv_grid.Add(self.pron_dicts_ctrl, flag=wx.EXPAND)

        self.zero_retention_chk = wx.CheckBox(
            adv_win, label="Zero retention (enterprise)", name="ttsZeroRetention"
        )
        self.zero_retention_chk.SetToolTip("Disables history features; enterprise accounts only")
        adv_grid.Add(self.zero_retention_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        self.pvc_as_ivc_chk = wx.CheckBox(
            adv_win, label="Use PVC as IVC", name="ttsPvcAsIvc"
        )
        adv_grid.Add(self.pvc_as_ivc_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        adv_win_sizer = wx.BoxSizer(wx.VERTICAL)
        adv_win_sizer.Add(adv_grid, proportion=1, flag=wx.EXPAND | wx.ALL, border=4)
        adv_win.SetSizer(adv_win_sizer)
        sizer.Add(self.advanced_pane, flag=wx.EXPAND | wx.ALL, border=6)

        # ---- Actions ----------------------------------------------------
        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.generate_btn = wx.Button(self, label="&Generate", name="ttsGenerate")
        self.generate_btn.Bind(wx.EVT_BUTTON, self.on_generate)
        btn_row.Add(self.generate_btn)

        self.play_btn = wx.Button(self, label="&Play", name="ttsPlay")
        self.play_btn.Bind(wx.EVT_BUTTON, self.on_play)
        self.play_btn.Disable()
        btn_row.Add(self.play_btn, flag=wx.LEFT, border=6)

        self.save_btn = wx.Button(self, label="&Save as…", name="ttsSave")
        self.save_btn.Bind(wx.EVT_BUTTON, self.on_save)
        self.save_btn.Disable()
        btn_row.Add(self.save_btn, flag=wx.LEFT, border=6)
        sizer.Add(btn_row, flag=wx.ALL, border=6)

        self.status = wx.StaticText(self, label="", name="ttsStatus")
        sizer.Add(self.status, flag=wx.LEFT | wx.BOTTOM, border=6)

        self.SetSizer(sizer)

    # ------------------------------------------------------------------
    # Voice loading / routing
    # ------------------------------------------------------------------
    def _ensure_client(self) -> ElevenLabsClient:
        if self.client:
            return self.client
        api_key = storage.load_api_key()
        if not api_key:
            raise RuntimeError("API key not configured")
        self.client = ElevenLabsClient(api_key)
        return self.client

    def _load_voices_async(self) -> None:
        def worker() -> None:
            try:
                client = self._ensure_client()
                voices = tts_api.list_voices(client)
            except Exception as exc:  # noqa: BLE001
                wx.CallAfter(self.status.SetLabel, f"Failed to load voices: {exc}")
                return
            wx.CallAfter(self._on_voices_loaded, voices or [])

        threading.Thread(target=worker, daemon=True, name="tts-voices").start()

    def _on_voices_loaded(self, voices: list[dict[str, typing.Any]]) -> None:
        if not voices:
            voices = [
                {"voice_id": tts_api.DEFAULT_VOICE_ID, "name": "Rachel"}
            ]
        self.available_voices = voices
        self.voice_picker.set_voices(voices)
        self.status.SetLabel(f"Loaded {len(voices)} voices")

    def use_voice(self, voice_id: str, voice_name: str = "") -> None:
        """Called by the main window when another tab hands a voice here."""
        if not voice_id:
            return
        if self.voice_picker.select_voice_id(voice_id):
            return
        voice = {"voice_id": voice_id, "name": voice_name or voice_id}
        self.available_voices.append(voice)
        self.voice_picker.append_voice(voice)

    # ------------------------------------------------------------------
    def _selected_voice_id(self) -> str | None:
        return self.voice_picker.selected_voice_id()

    def _on_advanced_toggle(self, _event: wx.Event) -> None:
        self.Layout()
        self.Refresh()

    @staticmethod
    def _parse_int(raw: str) -> int | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError:
            return None

    @staticmethod
    def _parse_csv(raw: str, limit: int = 3) -> list[str] | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        items = [s.strip() for s in raw.split(",") if s.strip()]
        return items[:limit] or None

    @staticmethod
    def _parse_pron_dicts(
        raw: str,
    ) -> list[dict[str, str]] | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        result: list[dict[str, str]] = []
        for entry in raw.split(","):
            entry = entry.strip()
            if not entry:
                continue
            if ":" in entry:
                dict_id, version_id = entry.split(":", 1)
                result.append(
                    {
                        "pronunciation_dictionary_id": dict_id.strip(),
                        "version_id": version_id.strip(),
                    }
                )
            else:
                result.append({"pronunciation_dictionary_id": entry})
        return result[:3] or None

    def _collect_advanced(self) -> dict[str, typing.Any]:
        norm = self.text_norm_choice.GetValue()
        if norm == "(default)":
            norm_val: str | None = None
        else:
            norm_val = norm
        latency_raw = self.latency_choice.GetValue()
        latency_val = self._parse_int(latency_raw) if latency_raw != "(default)" else None

        return {
            "language_code": self.language_code_ctrl.GetValue().strip() or None,
            "seed": self._parse_int(self.seed_ctrl.GetValue()),
            "previous_text": self.prev_text_ctrl.GetValue().strip() or None,
            "next_text": self.next_text_ctrl.GetValue().strip() or None,
            "previous_request_ids": self._parse_csv(self.prev_ids_ctrl.GetValue()),
            "next_request_ids": self._parse_csv(self.next_ids_ctrl.GetValue()),
            "pronunciation_dictionary_locators": self._parse_pron_dicts(
                self.pron_dicts_ctrl.GetValue()
            ),
            "apply_text_normalization": norm_val,
            "optimize_streaming_latency": latency_val,
            "enable_logging": False if self.zero_retention_chk.GetValue() else None,
            "use_pvc_as_ivc": True if self.pvc_as_ivc_chk.GetValue() else None,
        }

    def on_generate(self, _event: wx.Event) -> None:
        text = self.text_ctrl.GetValue().strip()
        if not text:
            wx.MessageBox("Enter text to synthesize.", "Validation", wx.OK | wx.ICON_WARNING)
            return
        try:
            client = self._ensure_client()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return

        voice_id = self._selected_voice_id()
        model = self.model_choice.GetValue()
        fmt = self.format_choice.GetValue() or "mp3"
        suffix = _FORMAT_MAP.get(fmt, ".mp3")

        voice_settings = {
            "stability": self.stability_slider.GetValue() / 100.0,
            "similarity_boost": self.similarity_slider.GetValue() / 100.0,
            "style": self.style_slider.GetValue() / 100.0,
        }

        advanced = self._collect_advanced()
        # Strip None values so we only meta-log fields the user actually set.
        advanced_meta = {k: v for k, v in advanced.items() if v is not None}

        meta = {
            "kind": "tts",
            "prompt": text,
            "voice_id": voice_id,
            "model": model or LATEST["tts"],
            "format": fmt,
            "voice_settings": voice_settings,
            "advanced": advanced_meta,
        }
        audio_path, _ = naming.next_asset_path("voices", text, suffix, meta=meta)

        self.generate_btn.Disable()
        self.play_btn.Disable()
        self.save_btn.Disable()
        self.status.SetLabel("Synthesizing…")

        def job_func() -> typing.Any:
            audio_bytes, _ = tts_api.synthesize_text(
                client,
                text=text,
                voice_id=voice_id,
                model=model,
                voice_settings=voice_settings,
                fmt=fmt,
                **{k: v for k, v in advanced.items() if v is not None},
            )
            with open(audio_path, "wb") as fh:
                fh.write(audio_bytes)
            return {"path": audio_path}

        def on_complete(job: typing.Any) -> None:
            if job.error is not None:
                wx.CallAfter(self._on_job_failed, str(job.error))
                return
            wx.CallAfter(self._on_job_success, (job.result or {}).get("path"))

        self.job_queue.submit(job_func, callback=on_complete)

    def _on_job_failed(self, message: str) -> None:
        self.status.SetLabel(f"Failed: {message}")
        wx.MessageBox(f"TTS failed: {message}", "Error", wx.OK | wx.ICON_ERROR)
        self.generate_btn.Enable()

    def _on_job_success(self, path: str | None) -> None:
        self.latest_audio_path = path
        self.status.SetLabel(f"Saved: {os.path.basename(path or '')}")
        self.generate_btn.Enable()
        if path:
            self.play_btn.Enable()
            self.save_btn.Enable()

    # ------------------------------------------------------------------
    def on_play(self, _event: wx.Event) -> None:
        if not self.latest_audio_path or not os.path.exists(self.latest_audio_path):
            wx.MessageBox("Nothing to play — generate first.", "Not found", wx.OK | wx.ICON_WARNING)
            return
        try:
            play_file(self.latest_audio_path)
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(f"Failed to play: {exc}", "Error", wx.OK | wx.ICON_ERROR)

    def on_save(self, _event: wx.Event) -> None:
        if not self.latest_audio_path or not os.path.exists(self.latest_audio_path):
            wx.MessageBox("Nothing to save — generate first.", "Not found", wx.OK | wx.ICON_WARNING)
            return
        dlg = wx.FileDialog(
            self,
            "Save audio as",
            wildcard="Audio files (*.mp3;*.wav;*.ogg)|*.mp3;*.wav;*.ogg",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )
        try:
            if dlg.ShowModal() == wx.ID_OK:
                dest = dlg.GetPath()
                try:
                    with open(self.latest_audio_path, "rb") as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                    wx.MessageBox(f"Saved to: {dest}", "Saved", wx.OK | wx.ICON_INFORMATION)
                except Exception as exc:  # noqa: BLE001
                    wx.MessageBox(f"Failed to save: {exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            dlg.Destroy()
