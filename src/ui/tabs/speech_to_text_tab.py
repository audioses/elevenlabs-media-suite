import wx
import os
import threading
import typing

from api.client import ElevenLabsClient
from api import speech_to_text as stt_api
from config import storage

class SpeechToTextPanel(wx.Panel):
    def __init__(self, parent, job_queue, logger: typing.Callable[[str], None]):
        super().__init__(parent)
        self.job_queue = job_queue
        self.logger = logger
        self.client: typing.Optional[ElevenLabsClient] = None
        
        self._build_ui()

    def _build_ui(self):
        vbox = wx.BoxSizer(wx.VERTICAL)
        
        # File Input
        hbox1 = wx.BoxSizer(wx.HORIZONTAL)
        hbox1.Add(wx.StaticText(self, label="Audio File:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=6)
        self.file_picker = wx.FilePickerCtrl(self, message="Select audio to transcribe",
                                             wildcard="Audio files (*.mp3;*.wav;*.ogg;*.m4a)|*.mp3;*.wav;*.ogg;*.m4a")
        hbox1.Add(self.file_picker, proportion=1, flag=wx.EXPAND)
        vbox.Add(hbox1, flag=wx.EXPAND | wx.ALL, border=6)
        
        # Options
        hbox2 = wx.BoxSizer(wx.HORIZONTAL)
        hbox2.Add(wx.StaticText(self, label="Model:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=6)
        self.model_choice = wx.ComboBox(self, choices=["scribe_v1"], style=wx.CB_READONLY)
        self.model_choice.SetValue("scribe_v1")
        hbox2.Add(self.model_choice, flag=wx.RIGHT, border=12)
        
        hbox2.Add(wx.StaticText(self, label="Language (optional):"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=6)
        self.lang_ctrl = wx.TextCtrl(self, value="", size=(60, -1))
        self.lang_ctrl.SetHint("e.g. en")
        hbox2.Add(self.lang_ctrl, flag=wx.RIGHT, border=12)
        
        vbox.Add(hbox2, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=6)
        
        # Action Button
        self.transcribe_btn = wx.Button(self, label="Transcribe")
        self.transcribe_btn.Bind(wx.EVT_BUTTON, self.on_transcribe)
        vbox.Add(self.transcribe_btn, flag=wx.ALL, border=6)
        
        # Output
        vbox.Add(wx.StaticText(self, label="Transcription Result:"), flag=wx.LEFT | wx.TOP, border=6)
        self.result_text = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(-1, 200))
        vbox.Add(self.result_text, proportion=1, flag=wx.EXPAND | wx.ALL, border=6)
        
        self.SetSizer(vbox)

    def _ensure_client(self):
        if self.client:
            return self.client
        api_key = storage.load_api_key()
        if not api_key:
            raise RuntimeError("API key not configured")
        self.client = ElevenLabsClient(api_key)
        return self.client

    def on_transcribe(self, event):
        path = self.file_picker.GetPath()
        if not path or not os.path.exists(path):
            wx.MessageBox("Please select a valid audio file.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        model_id = self.model_choice.GetValue()
        lang_code = self.lang_ctrl.GetValue().strip() or None

        try:
            client = self._ensure_client()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return

        self.transcribe_btn.Disable()
        self.result_text.SetValue("Transcribing... please wait.")
        self.logger("Submitting STT job...")

        def job_func():
            try:
                # Transcribe
                result = stt_api.transcribe(client, path, model_id=model_id, language_code=lang_code)
                # Check if result has .text or is a dict
                text = ""
                if hasattr(result, "text"):
                    text = result.text
                elif isinstance(result, dict) and "text" in result:
                    text = result["text"]
                else:
                    text = str(result)
                return {"text": text}
            except Exception as e:
                return {"error": str(e)}

        def on_complete(job):
            res = job.result
            if not res:
                wx.CallAfter(self._on_failure, "Unknown error")
                return
            if "error" in res:
                wx.CallAfter(self._on_failure, res["error"])
                return
            
            text = res.get("text", "")
            wx.CallAfter(self._on_success, text)

        # JobQueue expects a callable that returns the result
        def wrapper():
            return job_func()

        self.job_queue.submit(wrapper, callback=on_complete)

    def _on_failure(self, error):
        self.logger(f"STT failed: {error}")
        self.result_text.SetValue(f"Error: {error}")
        self.transcribe_btn.Enable()
        wx.MessageBox(f"Transcription failed: {error}", "Error", wx.OK | wx.ICON_ERROR)

    def _on_success(self, text):
        self.logger("STT finished.")
        self.result_text.SetValue(text)
        self.transcribe_btn.Enable()
