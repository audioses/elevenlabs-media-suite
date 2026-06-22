import os
import threading
import typing

import wx

from api import speech_to_speech as sts_api
from api import tts as tts_api
from api.client import ElevenLabsClient
from config import storage
from ui.audio_player import play_file
from ui.media_controls import MediaControls
from ui.voice_picker import VoicePicker


class VoiceChangerPanel(wx.Panel):
    def __init__(self, parent, job_queue, logger: typing.Callable[[str], None]):
        super().__init__(parent)
        self.job_queue = job_queue
        self.logger = logger
        self.client: ElevenLabsClient | None = None
        self.latest_audio_path: str | None = None
        self.latest_content_type: str | None = None

        self._build_ui()
        self._load_voices_async()

    def _build_ui(self):
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Input Audio File
        file_row = wx.BoxSizer(wx.HORIZONTAL)
        file_row.Add(wx.StaticText(self, label="Input Audio:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=6)
        self.file_picker = wx.FilePickerCtrl(self, message="Select audio file",
                                             wildcard="Audio files (*.mp3;*.wav;*.ogg;*.m4a)|*.mp3;*.wav;*.ogg;*.m4a")
        file_row.Add(self.file_picker, proportion=1, flag=wx.EXPAND)
        sizer.Add(file_row, flag=wx.EXPAND | wx.ALL, border=6)

        # Voice & Model Selection
        row = wx.BoxSizer(wx.HORIZONTAL)

        # Voice (reusable picker with inline preview)
        self.voice_picker = VoicePicker(
            self,
            label="&Target voice:",
            name_prefix="vcVoice",
            combo_size=(220, -1),
        )
        row.Add(self.voice_picker, proportion=1, flag=wx.RIGHT, border=10)

        # Model
        row.Add(
            wx.StaticText(self, label="&Model:", name="vcModelLabel"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=6,
        )
        self.model_choice = wx.ComboBox(
            self,
            choices=[
                "eleven_multilingual_sts_v2",
                "eleven_english_sts_v2",
            ],
            style=wx.CB_READONLY,
            name="vcModelSelect",
        )
        self.model_choice.SetSelection(0)
        row.Add(self.model_choice, flag=wx.RIGHT, border=6)

        sizer.Add(row, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=6)

        # Voice settings sliders
        settings_box = wx.StaticBoxSizer(wx.StaticBox(self, label="Voice settings"), wx.HORIZONTAL)
        settings_box.Add(
            wx.StaticText(self, label="Stability:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.stability_slider = wx.Slider(self, value=50, minValue=0, maxValue=100)
        settings_box.Add(self.stability_slider, proportion=1, flag=wx.EXPAND | wx.RIGHT, border=12)
        settings_box.Add(
            wx.StaticText(self, label="Similarity:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.similarity_slider = wx.Slider(self, value=75, minValue=0, maxValue=100)
        settings_box.Add(self.similarity_slider, proportion=1, flag=wx.EXPAND | wx.RIGHT, border=12)
        settings_box.Add(
            wx.StaticText(self, label="Style:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.style_slider = wx.Slider(self, value=0, minValue=0, maxValue=100)
        settings_box.Add(self.style_slider, proportion=1, flag=wx.EXPAND)
        sizer.Add(settings_box, flag=wx.EXPAND | wx.ALL, border=6)

        # Advanced options
        self.advanced_pane = wx.CollapsiblePane(
            self, label="Advanced options", style=wx.CP_DEFAULT_STYLE | wx.CP_NO_TLW_RESIZE
        )
        self.advanced_pane.Bind(
            wx.EVT_COLLAPSIBLEPANE_CHANGED, lambda _e: (self.Layout(), self.Refresh())
        )
        adv_win = self.advanced_pane.GetPane()
        adv_grid = wx.FlexGridSizer(rows=0, cols=4, hgap=8, vgap=6)
        adv_grid.AddGrowableCol(1, 1)
        adv_grid.AddGrowableCol(3, 1)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Seed:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.seed_ctrl = wx.TextCtrl(adv_win, size=(110, -1), name="vcSeed")
        self.seed_ctrl.SetHint("0–4294967295")
        adv_grid.Add(self.seed_ctrl, flag=wx.EXPAND)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Output format:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.output_format_choice = wx.ComboBox(
            adv_win,
            choices=[
                "mp3_44100_128",
                "mp3_44100_192",
                "mp3_22050_32",
                "pcm_44100",
                "pcm_24000",
                "pcm_16000",
                "ulaw_8000",
            ],
            style=wx.CB_READONLY,
            name="vcOutputFormat",
        )
        self.output_format_choice.SetSelection(0)
        adv_grid.Add(self.output_format_choice, flag=wx.EXPAND)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Input file format:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.file_format_choice = wx.ComboBox(
            adv_win,
            choices=["(default)", "other", "pcm_s16le_16"],
            style=wx.CB_READONLY,
            name="vcFileFormat",
        )
        self.file_format_choice.SetSelection(0)
        adv_grid.Add(self.file_format_choice, flag=wx.EXPAND)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Streaming latency:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.latency_choice = wx.ComboBox(
            adv_win,
            choices=["(default)", "0", "1", "2", "3", "4"],
            style=wx.CB_READONLY,
            name="vcLatency",
        )
        self.latency_choice.SetSelection(0)
        adv_grid.Add(self.latency_choice, flag=wx.EXPAND)

        self.remove_bg_chk = wx.CheckBox(
            adv_win, label="Remove background &noise", name="vcRemoveBg"
        )
        self.remove_bg_chk.SetToolTip("Isolate the voice from background noise before conversion")
        adv_grid.Add(self.remove_bg_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        self.zero_retention_chk = wx.CheckBox(
            adv_win, label="Zero retention (enterprise)", name="vcZeroRetention"
        )
        adv_grid.Add(self.zero_retention_chk, flag=wx.ALIGN_CENTER_VERTICAL)
        # Padding cells.
        adv_grid.Add(wx.StaticText(adv_win, label=""))
        adv_grid.Add(wx.StaticText(adv_win, label=""))

        adv_sizer = wx.BoxSizer(wx.VERTICAL)
        adv_sizer.Add(adv_grid, proportion=1, flag=wx.EXPAND | wx.ALL, border=4)
        adv_win.SetSizer(adv_sizer)
        sizer.Add(self.advanced_pane, flag=wx.EXPAND | wx.ALL, border=6)

        # Media Controls
        self.controls = MediaControls(self,
                                      on_generate=self.on_generate,
                                      on_play=self.on_play,
                                      on_save=self.on_save,
                                      show_play_sfx=False,
                                      show_play_music=False)
        sizer.Add(self.controls, flag=wx.ALL, border=6)

        self.SetSizer(sizer)

    def _ensure_client(self):
        if self.client:
            return self.client
        api_key = storage.load_api_key()
        if not api_key:
            raise RuntimeError("API key not configured")
        self.client = ElevenLabsClient(api_key)
        return self.client

    def _load_voices_async(self):
        def _task():
            try:
                client = self._ensure_client()
                data = tts_api.list_voices(client)
                if isinstance(data, dict) and "voices" in data:
                    raw = data["voices"]
                elif isinstance(data, list):
                    raw = data
                else:
                    raw = data.get("data") if isinstance(data, dict) else []

                voices: list = []
                for v in raw or []:
                    vid = (
                        v.get("voice_id")
                        or v.get("id")
                        or v.get("voiceId")
                        or v.get("uuid")
                    )
                    if not vid:
                        continue
                    voices.append(
                        {
                            "voice_id": vid,
                            "name": v.get("name") or v.get("label") or vid,
                            "preview_url": v.get("preview_url"),
                        }
                    )

                wx.CallAfter(self.voice_picker.set_voices, voices)
                self.logger("Loaded voices for Voice Changer")
            except Exception as e:
                self.logger(f"Failed to load voices: {e}")

        threading.Thread(target=_task, daemon=True).start()

    def on_generate(self, event):
        input_path = self.file_picker.GetPath()
        if not input_path or not os.path.exists(input_path):
            wx.MessageBox("Please select a valid input audio file.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        voice_id = self.voice_picker.selected_voice_id()
        if not voice_id:
            wx.MessageBox("Please select a target voice.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        model_id = self.model_choice.GetValue()

        try:
            client = self._ensure_client()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return

        voice_settings = {
            "stability": self.stability_slider.GetValue() / 100.0,
            "similarity_boost": self.similarity_slider.GetValue() / 100.0,
            "style": self.style_slider.GetValue() / 100.0,
        }

        seed_raw = self.seed_ctrl.GetValue().strip()
        try:
            seed_val: int | None = int(seed_raw) if seed_raw else None
        except ValueError:
            seed_val = None

        output_format = self.output_format_choice.GetValue() or "mp3_44100_128"
        file_format_val = self.file_format_choice.GetValue()
        file_format: str | None = None if file_format_val == "(default)" else file_format_val
        latency_val = self.latency_choice.GetValue()
        latency: int | None = None
        if latency_val and latency_val != "(default)":
            try:
                latency = int(latency_val)
            except ValueError:
                latency = None
        remove_bg = self.remove_bg_chk.GetValue() or None
        enable_logging = False if self.zero_retention_chk.GetValue() else None

        suffix = ".wav" if output_format.startswith(("pcm", "wav")) else ".mp3"

        self.controls.disable_all()
        self.logger("Submitting Speech-to-Speech job...")

        def job_func():
            try:
                audio_bytes, content_type = sts_api.convert(
                    client,
                    input_path,
                    voice_id,
                    model_id,
                    output_format=output_format,
                    voice_settings=voice_settings,
                    seed=seed_val,
                    remove_background_noise=remove_bg,
                    file_format=file_format,
                    enable_logging=enable_logging,
                    optimize_streaming_latency=latency,
                )
                path = storage.create_asset_file("voices", suffix=suffix, prefix="elevenlabs_sts_")
                with open(path, "wb") as f:
                    f.write(audio_bytes)
                return {"path": path, "content_type": content_type}
            except Exception as e:
                return {"error": str(e)}

        def on_complete(job):
            result = job.result
            if not result:
                wx.CallAfter(self._on_job_failed, "Unknown error")
                return
            if "error" in result:
                wx.CallAfter(self._on_job_failed, result["error"])
                return

            path = result.get("path")
            ct = result.get("content_type")
            self.latest_audio_path = path
            self.latest_content_type = ct
            wx.CallAfter(self._on_job_success, path)

        # Wrapper to match job queue signature
        def wrapper():
            return job_func()

        self.job_queue.submit(wrapper, callback=on_complete)

    def _on_job_failed(self, message):
        self.logger(f"STS job failed: {message}")
        wx.MessageBox(f"Conversion failed: {message}", "Error", wx.OK | wx.ICON_ERROR)
        self.controls.enable_all() # Re-enable inputs
        # But actually enable_all enables play/save too which might be empty.
        # So we should only enable Generate.
        self.controls.generate_btn.Enable()
        self.controls.play_btn.Disable()
        self.controls.save_btn.Disable()

    def _on_job_success(self, path):
        self.logger(f"STS job finished: {path}")
        self.controls.enable_all() # Now Play/Save are valid

    def on_play(self, event):
        if not self.latest_audio_path:
            return
        try:
            play_file(self.latest_audio_path)
        except Exception as e:
            wx.MessageBox(f"Playback failed: {e}", "Error", wx.OK | wx.ICON_ERROR)

    def on_save(self, event):
        if not self.latest_audio_path:
            return
        dlg = wx.FileDialog(self, "Save audio as", wildcard="MP3 files (*.mp3)|*.mp3",
                            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT)
        if dlg.ShowModal() == wx.ID_OK:
            dest = dlg.GetPath()
            try:
                with open(self.latest_audio_path, "rb") as src, open(dest, "wb") as dst:
                    dst.write(src.read())
                wx.MessageBox(f"Saved to {dest}", "Saved", wx.OK | wx.ICON_INFORMATION)
            except Exception as e:
                wx.MessageBox(f"Save failed: {e}", "Error", wx.OK | wx.ICON_ERROR)
        dlg.Destroy()
