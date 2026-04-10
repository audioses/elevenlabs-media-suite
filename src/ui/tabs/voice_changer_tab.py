import wx
import os
import threading
import typing

from api.client import ElevenLabsClient
from api import speech_to_speech as sts_api
from api import tts as tts_api
from config import storage
from ui.media_controls import MediaControls
from ui.audio_player import play_file

class VoiceChangerPanel(wx.Panel):
    def __init__(self, parent, job_queue, logger: typing.Callable[[str], None]):
        super().__init__(parent)
        self.job_queue = job_queue
        self.logger = logger
        self.client: typing.Optional[ElevenLabsClient] = None
        self.latest_audio_path: typing.Optional[str] = None
        self.latest_content_type: typing.Optional[str] = None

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
        
        # Voice
        row.Add(wx.StaticText(self, label="Target Voice:"), flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL, border=6)
        self.voice_choice = wx.ComboBox(self, choices=[], style=wx.CB_READONLY)
        row.Add(self.voice_choice, proportion=1, flag=wx.RIGHT, border=10)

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
                # Re-use TTS API's list_voices as it calls the same endpoint
                data = tts_api.list_voices(client)
                voices = []
                if isinstance(data, dict) and "voices" in data:
                    voices = data["voices"]
                elif isinstance(data, list):
                    voices = data
                else:
                    voices = data.get("data") if isinstance(data, dict) else []
                
                choices = []
                for v in voices:
                    vid = v.get("id") or v.get("voice_id") or v.get("voiceId") or v.get("uuid")
                    name = v.get("name") or v.get("label") or vid
                    if vid:
                        choices.append(f"{name} ({vid})")
                
                if not choices:
                    choices = ["No voices found"]
                
                wx.CallAfter(self.voice_choice.Set, choices)
                wx.CallAfter(self.voice_choice.SetSelection, 0)
                self.logger("Loaded voices for Voice Changer")
            except Exception as e:
                self.logger(f"Failed to load voices: {e}")

        threading.Thread(target=_task, daemon=True).start()

    def on_generate(self, event):
        input_path = self.file_picker.GetPath()
        if not input_path or not os.path.exists(input_path):
            wx.MessageBox("Please select a valid input audio file.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        voice_sel = self.voice_choice.GetValue()
        if not voice_sel:
            wx.MessageBox("Please select a target voice.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        voice_id = None
        if "(" in voice_sel and voice_sel.endswith(")"):
            voice_id = voice_sel.split("(")[-1].rstrip(")")
        else:
            voice_id = voice_sel

        model_id = self.model_choice.GetValue()

        try:
            client = self._ensure_client()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return

        self.controls.disable_all()
        self.logger("Submitting Speech-to-Speech job...")

        def job_func():
            try:
                audio_bytes, content_type = sts_api.convert(client, input_path, voice_id, model_id)
                suffix = ".mp3" # SDK typically returns mp3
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
