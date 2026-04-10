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
        self.client: typing.Optional[ElevenLabsClient] = None
        self.available_voices: typing.List[typing.Dict[str, typing.Any]] = []
        self.latest_audio_path: typing.Optional[str] = None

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
        row.Add(
            wx.StaticText(self, label="&Voice:"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=4,
        )
        self.voice_choice = wx.ComboBox(
            self, choices=[], style=wx.CB_READONLY, name="ttsVoiceSelect", size=(220, -1)
        )
        row.Add(self.voice_choice, flag=wx.RIGHT, border=12)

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

    def _on_voices_loaded(self, voices: typing.List[typing.Dict[str, typing.Any]]) -> None:
        self.available_voices = voices
        labels = [f"{v.get('name') or v.get('voice_id')} ({v.get('voice_id')})" for v in voices]
        if not labels:
            labels = [f"Rachel ({tts_api.DEFAULT_VOICE_ID})"]
        self.voice_choice.Set(labels)
        self.voice_choice.SetSelection(0)
        self.status.SetLabel(f"Loaded {len(voices)} voices")

    def use_voice(self, voice_id: str, voice_name: str = "") -> None:
        """Called by the main window when another tab hands a voice here."""
        if not voice_id:
            return
        # Make sure the voice is present in the combobox; append if missing.
        for idx, v in enumerate(self.available_voices):
            if v.get("voice_id") == voice_id:
                self.voice_choice.SetSelection(idx)
                return
        label = f"{voice_name or voice_id} ({voice_id})"
        self.available_voices.append({"voice_id": voice_id, "name": voice_name or voice_id})
        self.voice_choice.Append(label)
        self.voice_choice.SetSelection(self.voice_choice.GetCount() - 1)

    # ------------------------------------------------------------------
    def _selected_voice_id(self) -> typing.Optional[str]:
        idx = self.voice_choice.GetSelection()
        if idx == wx.NOT_FOUND or idx >= len(self.available_voices):
            value = self.voice_choice.GetValue()
            if "(" in value and value.endswith(")"):
                return value.split("(")[-1].rstrip(")")
            return None
        return self.available_voices[idx].get("voice_id")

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

        meta = {
            "kind": "tts",
            "prompt": text,
            "voice_id": voice_id,
            "model": model or LATEST["tts"],
            "format": fmt,
            "voice_settings": voice_settings,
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

    def _on_job_success(self, path: typing.Optional[str]) -> None:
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
