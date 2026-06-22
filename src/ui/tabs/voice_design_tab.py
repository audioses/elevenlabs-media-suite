"""Voice Design tab - generate a new voice from a natural-language prompt."""

from __future__ import annotations

import base64
import os
import typing

import wx

from api import voice_design
from api.models import selector_choices
from config import logger as app_logger
from config import storage
from ui.audio_player import play_file
from ui.media_controls import MediaControls


class VoiceDesignPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.log = app_logger.get_logger("ui.voice_design")
        self.latest_audio_path: str | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        header = wx.StaticText(self, label="Voice Design", name="voiceDesignHeader")
        header.SetFont(
            wx.Font(12, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        )
        vbox.Add(header, flag=wx.ALL, border=10)

        subtitle = wx.StaticText(
            self,
            label="Describe the voice you want, then enter sample text to hear a preview.",
            name="voiceDesignSubtitle",
        )
        vbox.Add(subtitle, flag=wx.LEFT | wx.RIGHT | wx.BOTTOM, border=10)

        vbox.Add(
            wx.StaticText(self, label="&Description:", name="voiceDesignDescriptionLabel"),
            flag=wx.LEFT | wx.TOP,
            border=10,
        )
        self.desc_ctrl = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE,
            size=(-1, 80),
            name="voiceDesignDescriptionInput",
        )
        self.desc_ctrl.SetHint("e.g. A warm elderly British narrator, slightly gravelly")
        vbox.Add(self.desc_ctrl, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        vbox.Add(
            wx.StaticText(self, label="Sample &text:", name="voiceDesignTextLabel"),
            flag=wx.LEFT | wx.TOP,
            border=10,
        )
        self.text_ctrl = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE,
            size=(-1, 80),
            name="voiceDesignTextInput",
            value="This is a preview of the generated voice.",
        )
        vbox.Add(self.text_ctrl, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

        # Basic controls row
        row1 = wx.BoxSizer(wx.HORIZONTAL)
        row1.Add(
            wx.StaticText(self, label="&Model:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.model_choice = wx.ComboBox(
            self,
            choices=selector_choices("ttv"),
            style=wx.CB_READONLY,
            name="voiceDesignModel",
        )
        self.model_choice.SetSelection(0)
        row1.Add(self.model_choice, flag=wx.RIGHT, border=12)

        self.auto_text_chk = wx.CheckBox(
            self, label="Auto-&generate text", name="voiceDesignAutoText"
        )
        self.auto_text_chk.SetToolTip(
            "Let the API generate suitable preview text from the description"
        )
        row1.Add(self.auto_text_chk, flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=12)

        self.enhance_chk = wx.CheckBox(
            self, label="&Enhance description", name="voiceDesignEnhance"
        )
        self.enhance_chk.SetToolTip("Auto-expand short prompts with AI before generating")
        row1.Add(self.enhance_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        vbox.Add(row1, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, border=10)

        # Tuning sliders row
        tuning_box = wx.StaticBoxSizer(wx.StaticBox(self, label="Tuning"), wx.HORIZONTAL)
        tuning_box.Add(
            wx.StaticText(self, label="Guidance:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.guidance_slider = wx.Slider(self, value=5, minValue=0, maxValue=100)
        self.guidance_slider.SetToolTip("Prompt adherence (value ÷ 10 = guidance_scale)")
        tuning_box.Add(self.guidance_slider, proportion=1, flag=wx.EXPAND | wx.RIGHT, border=12)

        tuning_box.Add(
            wx.StaticText(self, label="Loudness:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.loudness_slider = wx.Slider(self, value=0, minValue=-100, maxValue=100)
        self.loudness_slider.SetToolTip("Output volume (-1 .. 1)")
        tuning_box.Add(self.loudness_slider, proportion=1, flag=wx.EXPAND | wx.RIGHT, border=12)

        tuning_box.Add(
            wx.StaticText(self, label="Quality:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.quality_slider = wx.Slider(self, value=50, minValue=0, maxValue=100)
        self.quality_slider.SetToolTip("Higher = better fidelity, less variety")
        tuning_box.Add(self.quality_slider, proportion=1, flag=wx.EXPAND)
        vbox.Add(tuning_box, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, border=10)

        # Seed + prompt strength + reference audio row
        row2 = wx.BoxSizer(wx.HORIZONTAL)
        row2.Add(
            wx.StaticText(self, label="Seed:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.seed_ctrl = wx.TextCtrl(self, size=(110, -1), name="voiceDesignSeed")
        self.seed_ctrl.SetHint("(optional)")
        row2.Add(self.seed_ctrl, flag=wx.RIGHT, border=12)

        row2.Add(
            wx.StaticText(self, label="Prompt strength:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.prompt_strength_ctrl = wx.TextCtrl(self, size=(60, -1), name="voiceDesignPromptStrength")
        self.prompt_strength_ctrl.SetHint("0–1")
        self.prompt_strength_ctrl.SetToolTip(
            "Balance of prompt vs reference audio (eleven_ttv_v3 with reference audio only)"
        )
        row2.Add(self.prompt_strength_ctrl, flag=wx.RIGHT, border=12)

        row2.Add(
            wx.StaticText(self, label="Reference audio:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.reference_picker = wx.FilePickerCtrl(
            self,
            message="Select reference audio",
            wildcard="Audio files (*.mp3;*.wav;*.ogg;*.m4a;*.flac)|*.mp3;*.wav;*.ogg;*.m4a;*.flac",
            name="voiceDesignReferencePicker",
        )
        self.reference_picker.SetToolTip("eleven_ttv_v3 only")
        row2.Add(self.reference_picker, proportion=1, flag=wx.EXPAND)

        vbox.Add(row2, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, border=10)

        self.controls = MediaControls(
            self,
            on_generate=self.on_generate,
            on_play=self.on_play,
            on_save=self.on_save,
            show_play_sfx=False,
            show_play_music=False,
        )
        if self.controls.generate_btn is not None:
            self.controls.generate_btn.SetLabel("&Generate Voice Preview")
        vbox.Add(self.controls, flag=wx.ALL, border=10)

        self.status_text = wx.StaticText(self, label="Ready.", name="voiceDesignStatus")
        vbox.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=10)

        self.SetSizer(vbox)

    def _set_status(self, msg: str) -> None:
        wx.CallAfter(self.status_text.SetLabel, msg)

    def on_generate(self, event: wx.Event) -> None:
        description = self.desc_ctrl.GetValue().strip()
        text = self.text_ctrl.GetValue().strip()
        auto_generate = self.auto_text_chk.GetValue()
        if not description:
            wx.MessageBox("Please enter a voice description.", "Validation", wx.OK | wx.ICON_WARNING)
            return
        if not text and not auto_generate:
            wx.MessageBox(
                "Please enter sample text (or enable Auto-generate text).",
                "Validation",
                wx.OK | wx.ICON_WARNING,
            )
            return

        model_raw = self.model_choice.GetValue()
        model_id: str | None
        if not model_raw or "latest" in model_raw.lower():
            model_id = None
        else:
            model_id = model_raw

        seed_raw = self.seed_ctrl.GetValue().strip()
        try:
            seed_val: int | None = int(seed_raw) if seed_raw else None
        except ValueError:
            seed_val = None

        prompt_strength_raw = self.prompt_strength_ctrl.GetValue().strip()
        try:
            prompt_strength_val: float | None = (
                float(prompt_strength_raw) if prompt_strength_raw else None
            )
        except ValueError:
            prompt_strength_val = None

        # Slider ranges → API ranges.
        guidance_scale_val = self.guidance_slider.GetValue() / 10.0  # 0..10
        loudness_val = self.loudness_slider.GetValue() / 100.0  # -1..1
        quality_val = self.quality_slider.GetValue() / 100.0  # 0..1
        should_enhance = self.enhance_chk.GetValue() or None

        # Reference audio → base64.
        reference_b64: str | None = None
        ref_path = self.reference_picker.GetPath()
        if ref_path and os.path.exists(ref_path):
            try:
                with open(ref_path, "rb") as fh:
                    reference_b64 = base64.b64encode(fh.read()).decode("ascii")
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(
                    f"Could not read reference audio: {exc}",
                    "Error",
                    wx.OK | wx.ICON_WARNING,
                )
                return

        self.controls.disable_all()
        self._set_status("Designing voice...")
        self.log.info("Voice design started")

        def job() -> typing.Any:
            try:
                audio_bytes, _ = voice_design.design_voice(
                    self.client,
                    voice_description=description,
                    text=text or None,
                    model_id=model_id,
                    auto_generate_text=auto_generate or None,
                    loudness=loudness_val,
                    seed=seed_val,
                    guidance_scale=guidance_scale_val,
                    should_enhance=should_enhance,
                    quality=quality_val,
                    reference_audio_base64=reference_b64,
                    prompt_strength=prompt_strength_val,
                )
                out_path = storage.create_asset_file(
                    "voices", suffix=".mp3", prefix="elevenlabs_design_"
                )
                with open(out_path, "wb") as fh:
                    fh.write(audio_bytes)
                return {"path": out_path}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def done(job_obj: typing.Any) -> None:
            result = job_obj.result or {}
            if "error" in result:
                wx.CallAfter(self._on_error, result["error"])
                return
            wx.CallAfter(self._on_success, result.get("path"))

        self.job_queue.submit(job, callback=done)

    def _on_success(self, path: str | None) -> None:
        self.latest_audio_path = path
        self._set_status(f"Preview ready: {path}")
        self.log.info("Voice design finished: %s", path)
        self.controls.enable_playback_controls()
        if self.controls.generate_btn is not None:
            self.controls.generate_btn.Enable()

    def _on_error(self, message: str) -> None:
        self._set_status(f"Error: {message}")
        self.log.error("Voice design failed: %s", message)
        self.controls.enable_all()
        wx.MessageBox(f"Voice design failed:\n{message}", "Error", wx.OK | wx.ICON_ERROR)

    def on_play(self, event: wx.Event) -> None:
        if not self.latest_audio_path:
            return
        try:
            play_file(self.latest_audio_path)
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(f"Playback failed: {exc}", "Error", wx.OK | wx.ICON_ERROR)

    def on_save(self, event: wx.Event) -> None:
        if not self.latest_audio_path:
            return
        with wx.FileDialog(
            self,
            "Save voice preview",
            wildcard="MP3 files (*.mp3)|*.mp3",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            dest = dlg.GetPath()
            try:
                with open(self.latest_audio_path, "rb") as src, open(dest, "wb") as dst:
                    dst.write(src.read())
                self._set_status(f"Saved to {dest}")
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(f"Save failed: {exc}", "Error", wx.OK | wx.ICON_ERROR)
