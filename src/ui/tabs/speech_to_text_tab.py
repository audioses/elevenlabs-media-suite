"""Speech-to-Text tab - full Scribe API surface (diarization, word timestamps, etc.)."""

from __future__ import annotations

import json
import os
import typing

import wx

from api import speech_to_text as stt_api
from api.client import ElevenLabsClient
from api.models import LATEST, selector_choices
from config import storage


class SpeechToTextPanel(wx.Panel):
    def __init__(
        self,
        parent: wx.Window,
        job_queue: typing.Any,
        logger: typing.Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self.job_queue = job_queue
        self.logger = logger
        self.client: ElevenLabsClient | None = None
        self._last_result: typing.Any = None

        self._build_ui()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        vbox = wx.BoxSizer(wx.VERTICAL)

        # File Input
        hbox1 = wx.BoxSizer(wx.HORIZONTAL)
        hbox1.Add(
            wx.StaticText(self, label="Audio File:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.file_picker = wx.FilePickerCtrl(
            self,
            message="Select audio to transcribe",
            wildcard="Audio files (*.mp3;*.wav;*.ogg;*.m4a;*.flac;*.mp4)|*.mp3;*.wav;*.ogg;*.m4a;*.flac;*.mp4",
            name="sttFilePicker",
        )
        hbox1.Add(self.file_picker, proportion=1, flag=wx.EXPAND)
        vbox.Add(hbox1, flag=wx.EXPAND | wx.ALL, border=6)

        # Cloud URL alternative
        hbox_url = wx.BoxSizer(wx.HORIZONTAL)
        hbox_url.Add(
            wx.StaticText(self, label="…or URL:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.url_ctrl = wx.TextCtrl(self, name="sttUrl")
        self.url_ctrl.SetHint("https://… (mutually exclusive with file picker)")
        hbox_url.Add(self.url_ctrl, proportion=1, flag=wx.EXPAND)
        vbox.Add(hbox_url, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=6)

        # Model + language row
        hbox2 = wx.BoxSizer(wx.HORIZONTAL)
        hbox2.Add(
            wx.StaticText(self, label="Model:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.model_choice = wx.ComboBox(
            self,
            choices=selector_choices("stt"),
            style=wx.CB_READONLY,
            name="sttModel",
        )
        self.model_choice.SetSelection(0)
        hbox2.Add(self.model_choice, flag=wx.RIGHT, border=12)

        hbox2.Add(
            wx.StaticText(self, label="Language:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=6,
        )
        self.lang_ctrl = wx.TextCtrl(self, value="", size=(70, -1), name="sttLang")
        self.lang_ctrl.SetHint("e.g. en")
        hbox2.Add(self.lang_ctrl, flag=wx.RIGHT, border=12)

        self.tag_events_chk = wx.CheckBox(self, label="Tag audio &events", name="sttTagEvents")
        self.tag_events_chk.SetToolTip("Tag (laughter), (footsteps), etc.")
        hbox2.Add(self.tag_events_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        vbox.Add(hbox2, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=6)

        # Diarization row
        hbox3 = wx.BoxSizer(wx.HORIZONTAL)
        self.diarize_chk = wx.CheckBox(self, label="&Diarize speakers", name="sttDiarize")
        self.diarize_chk.SetToolTip("Annotate who is talking in each segment")
        hbox3.Add(self.diarize_chk, flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=12)

        hbox3.Add(
            wx.StaticText(self, label="Speakers:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.num_speakers_ctrl = wx.SpinCtrl(self, value="0", min=0, max=32, size=(60, -1), name="sttNumSpeakers")
        self.num_speakers_ctrl.SetToolTip("Max speakers (0 = auto, up to 32)")
        hbox3.Add(self.num_speakers_ctrl, flag=wx.RIGHT, border=12)

        hbox3.Add(
            wx.StaticText(self, label="Threshold:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.diarize_threshold_ctrl = wx.TextCtrl(self, value="", size=(60, -1), name="sttDiarThreshold")
        self.diarize_threshold_ctrl.SetHint("0–1")
        self.diarize_threshold_ctrl.SetToolTip(
            "Diarization sensitivity (only with diarize=True and speakers=0)"
        )
        hbox3.Add(self.diarize_threshold_ctrl, flag=wx.RIGHT, border=12)

        hbox3.Add(
            wx.StaticText(self, label="Timestamps:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.timestamps_choice = wx.ComboBox(
            self,
            choices=["(default)", "none", "word", "character"],
            style=wx.CB_READONLY,
            name="sttTimestamps",
        )
        self.timestamps_choice.SetSelection(0)
        hbox3.Add(self.timestamps_choice)

        vbox.Add(hbox3, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, border=6)

        # Advanced row (temperature, seed, file_format, multi-channel)
        hbox4 = wx.BoxSizer(wx.HORIZONTAL)
        hbox4.Add(
            wx.StaticText(self, label="Temperature:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.temperature_ctrl = wx.TextCtrl(self, value="", size=(60, -1), name="sttTemperature")
        self.temperature_ctrl.SetHint("0–2")
        hbox4.Add(self.temperature_ctrl, flag=wx.RIGHT, border=12)

        hbox4.Add(
            wx.StaticText(self, label="Seed:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.seed_ctrl = wx.TextCtrl(self, value="", size=(110, -1), name="sttSeed")
        self.seed_ctrl.SetHint("0–2147483647")
        hbox4.Add(self.seed_ctrl, flag=wx.RIGHT, border=12)

        hbox4.Add(
            wx.StaticText(self, label="File format:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.file_format_choice = wx.ComboBox(
            self,
            choices=["(default)", "other", "pcm_s16le_16"],
            style=wx.CB_READONLY,
            name="sttFileFormat",
        )
        self.file_format_choice.SetSelection(0)
        hbox4.Add(self.file_format_choice, flag=wx.RIGHT, border=12)

        self.multi_channel_chk = wx.CheckBox(self, label="Multi-&channel", name="sttMultiChannel")
        self.multi_channel_chk.SetToolTip("Treat each audio channel as a separate speaker stream")
        hbox4.Add(self.multi_channel_chk, flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=12)

        self.zero_retention_chk = wx.CheckBox(
            self, label="Zero retention", name="sttZeroRetention"
        )
        self.zero_retention_chk.SetToolTip("Enterprise-only: disables log/transcript storage")
        hbox4.Add(self.zero_retention_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        vbox.Add(hbox4, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, border=6)

        # Additional formats row
        hbox5 = wx.BoxSizer(wx.HORIZONTAL)
        hbox5.Add(
            wx.StaticText(self, label="Additional formats:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.additional_formats_ctrl = wx.TextCtrl(self, name="sttAdditionalFormats")
        self.additional_formats_ctrl.SetHint("comma-separated: srt, txt, docx, pdf, html, segmented_json")
        hbox5.Add(self.additional_formats_ctrl, proportion=1, flag=wx.EXPAND)
        vbox.Add(hbox5, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, border=6)

        # Action Buttons
        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.transcribe_btn = wx.Button(self, label="&Transcribe", name="sttTranscribe")
        self.transcribe_btn.Bind(wx.EVT_BUTTON, self.on_transcribe)
        btn_row.Add(self.transcribe_btn, flag=wx.RIGHT, border=6)

        self.save_json_btn = wx.Button(self, label="Save raw &JSON…", name="sttSaveJson")
        self.save_json_btn.Bind(wx.EVT_BUTTON, self.on_save_json)
        self.save_json_btn.Disable()
        btn_row.Add(self.save_json_btn)
        vbox.Add(btn_row, flag=wx.ALL, border=6)

        # Output
        vbox.Add(
            wx.StaticText(self, label="Transcription Result:"),
            flag=wx.LEFT | wx.TOP,
            border=6,
        )
        self.result_text = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            size=(-1, 240),
            name="sttResult",
        )
        vbox.Add(self.result_text, proportion=1, flag=wx.EXPAND | wx.ALL, border=6)

        self.SetSizer(vbox)

    # ------------------------------------------------------------------
    def _ensure_client(self) -> ElevenLabsClient:
        if self.client:
            return self.client
        api_key = storage.load_api_key()
        if not api_key:
            raise RuntimeError("API key not configured")
        self.client = ElevenLabsClient(api_key)
        return self.client

    @staticmethod
    def _opt_int(raw: str) -> int | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError:
            return None

    @staticmethod
    def _opt_float(raw: str) -> float | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    # ------------------------------------------------------------------
    def on_transcribe(self, _event: wx.Event) -> None:
        path = self.file_picker.GetPath() or None
        cloud_url = self.url_ctrl.GetValue().strip() or None
        if not path and not cloud_url:
            wx.MessageBox(
                "Please select a file or enter a URL.", "Validation", wx.OK | wx.ICON_WARNING
            )
            return
        if path and not os.path.exists(path):
            wx.MessageBox("File not found.", "Validation", wx.OK | wx.ICON_WARNING)
            return
        if path and cloud_url:
            # File picker takes precedence — clear URL to be explicit.
            cloud_url = None

        model_raw = self.model_choice.GetValue()
        model_id = LATEST["stt"] if (not model_raw or "latest" in model_raw.lower()) else model_raw
        lang_code = self.lang_ctrl.GetValue().strip() or None

        diarize = self.diarize_chk.GetValue() or None
        num_speakers = self.num_speakers_ctrl.GetValue() or None
        # SpinCtrl returns int; 0 means "auto".
        if num_speakers == 0:
            num_speakers = None
        diarization_threshold = self._opt_float(self.diarize_threshold_ctrl.GetValue())

        timestamps_raw = self.timestamps_choice.GetValue()
        timestamps = None if timestamps_raw == "(default)" else timestamps_raw

        file_format_raw = self.file_format_choice.GetValue()
        file_format = None if file_format_raw == "(default)" else file_format_raw

        additional_formats_raw = self.additional_formats_ctrl.GetValue().strip()
        additional_formats: list[typing.Any] | None = None
        if additional_formats_raw:
            additional_formats = [
                {"format": item.strip()}
                for item in additional_formats_raw.split(",")
                if item.strip()
            ] or None

        temperature = self._opt_float(self.temperature_ctrl.GetValue())
        seed = self._opt_int(self.seed_ctrl.GetValue())
        tag_events = self.tag_events_chk.GetValue()
        multi_channel = self.multi_channel_chk.GetValue() or None
        enable_logging = False if self.zero_retention_chk.GetValue() else None

        try:
            client = self._ensure_client()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return

        self.transcribe_btn.Disable()
        self.save_json_btn.Disable()
        self.result_text.SetValue("Transcribing... please wait.")
        self.logger("Submitting STT job...")

        def job_func() -> typing.Any:
            try:
                result = stt_api.transcribe(
                    client,
                    audio_file_path=path,
                    model_id=model_id,
                    language_code=lang_code,
                    tag_audio_events=tag_events,
                    cloud_storage_url=cloud_url,
                    num_speakers=num_speakers,
                    timestamps_granularity=timestamps,
                    diarize=diarize,
                    diarization_threshold=diarization_threshold,
                    additional_formats=additional_formats,
                    file_format=file_format,
                    temperature=temperature,
                    seed=seed,
                    use_multi_channel=multi_channel,
                    enable_logging=enable_logging,
                )
                return {"result": result}
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        def on_complete(job: typing.Any) -> None:
            res = job.result or {}
            if "error" in res:
                wx.CallAfter(self._on_failure, res["error"])
                return
            wx.CallAfter(self._on_success, res.get("result"))

        self.job_queue.submit(job_func, callback=on_complete)

    # ------------------------------------------------------------------
    def _on_failure(self, error: str) -> None:
        self.logger(f"STT failed: {error}")
        self.result_text.SetValue(f"Error: {error}")
        self.transcribe_btn.Enable()
        wx.MessageBox(f"Transcription failed: {error}", "Error", wx.OK | wx.ICON_ERROR)

    def _on_success(self, result: typing.Any) -> None:
        self.logger("STT finished.")
        self._last_result = result
        if hasattr(result, "text"):
            text = result.text
        elif isinstance(result, dict) and "text" in result:
            text = result["text"]
        else:
            text = str(result)
        self.result_text.SetValue(text or "(no text returned)")
        self.transcribe_btn.Enable()
        self.save_json_btn.Enable()

    def on_save_json(self, _event: wx.Event) -> None:
        if self._last_result is None:
            return
        # Convert pydantic/models to plain dict for JSON dump.
        payload: typing.Any
        if hasattr(self._last_result, "model_dump"):
            payload = self._last_result.model_dump()
        elif hasattr(self._last_result, "dict"):
            payload = self._last_result.dict()
        elif isinstance(self._last_result, dict):
            payload = self._last_result
        else:
            payload = {"text": str(self._last_result)}

        with wx.FileDialog(
            self,
            "Save transcription JSON",
            wildcard="JSON files (*.json)|*.json",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            try:
                with open(dlg.GetPath(), "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, indent=2, ensure_ascii=False, default=str)
                wx.MessageBox(
                    f"Saved to: {dlg.GetPath()}", "Saved", wx.OK | wx.ICON_INFORMATION
                )
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(f"Failed to save: {exc}", "Error", wx.OK | wx.ICON_ERROR)
