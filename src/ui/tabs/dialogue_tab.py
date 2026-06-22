"""Text to Dialogue Tab - multi-speaker expressive dialogue (``eleven_v3``).

Unlike plain TTS, this panel builds a sequence of speaker lines and
sends them as one dialogue request. Each line picks its own voice, so
the model produces a natural conversation with shared prosody and
turn-taking.
"""

from __future__ import annotations

import os
import typing

import wx

from api import dialogue as dialogue_api
from api import voice_library as voice_lib_api
from api.models import selector_choices
from config import naming, storage
from ui.audio_player import play_file
from ui.voice_picker import VoicePicker

AUDIO_TAGS_HINT = (
    "Audio tags: [laughing] [sigh] [whisper] [shouting] [crying] "
    "[excited] [sad] [sarcastic] [angry] [robotic] [narrator]"
)


class _DialogueLine(wx.Panel):
    """One row: reusable voice picker (with preview) + text + remove."""

    def __init__(
        self,
        parent: wx.Window,
        voices: typing.Sequence[dict[str, typing.Any]],
        on_remove: typing.Callable[[_DialogueLine], None],
        *,
        default_voice_id: str | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_remove = on_remove

        row = wx.BoxSizer(wx.HORIZONTAL)

        self.voice_picker = VoicePicker(
            self,
            label="Voice:",
            name_prefix="dialogueLineVoice",
            combo_size=(180, -1),
        )
        self.voice_picker.set_voices(voices)
        if default_voice_id:
            self.voice_picker.select_voice_id(default_voice_id)
        row.Add(self.voice_picker, flag=wx.RIGHT, border=6)

        self.text_ctrl = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE,
            size=(-1, 60),
            name="dialogueLineText",
        )
        row.Add(self.text_ctrl, proportion=1, flag=wx.RIGHT, border=6)

        remove_btn = wx.Button(self, label="×", size=(30, -1), name="dialogueLineRemove")
        remove_btn.SetToolTip("Remove this line")
        remove_btn.Bind(wx.EVT_BUTTON, self._fire_remove)
        row.Add(remove_btn, flag=wx.ALIGN_CENTER_VERTICAL)

        self.SetSizer(row)

    def _fire_remove(self, _event: wx.Event) -> None:
        self._on_remove(self)

    # ------------------------------------------------------------------
    def selected_voice_id(self) -> str | None:
        return self.voice_picker.selected_voice_id()

    def text(self) -> str:
        return self.text_ctrl.GetValue().strip()


class DialoguePanel(wx.Panel):
    """Multi-speaker dialogue generation panel."""

    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.latest_audio_path: str | None = None
        self.available_voices: list[dict[str, typing.Any]] = []
        self._lines: list[_DialogueLine] = []

        self._build_ui()
        self._load_voices_async()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = wx.BoxSizer(wx.VERTICAL)

        # ---- Header: model + info ---------------------------------------
        header = wx.BoxSizer(wx.HORIZONTAL)
        header.Add(
            wx.StaticText(self, label="&Model:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.model_choice = wx.ComboBox(
            self,
            choices=selector_choices("dialogue"),
            style=wx.CB_READONLY,
            name="dialogueModelSelect",
        )
        self.model_choice.SetSelection(0)
        header.Add(self.model_choice, flag=wx.RIGHT, border=12)

        header.Add(
            wx.StaticText(self, label="Output:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.format_choice = wx.ComboBox(
            self,
            choices=["mp3_44100_128", "mp3_44100_192", "pcm_44100", "wav_44100"],
            style=wx.CB_READONLY,
            name="dialogueFormatSelect",
        )
        self.format_choice.SetSelection(0)
        header.Add(self.format_choice)

        root.Add(header, flag=wx.ALL | wx.EXPAND, border=8)

        hint = wx.StaticText(self, label=AUDIO_TAGS_HINT, name="dialogueTagsHint")
        hint.SetForegroundColour(wx.Colour(100, 100, 100))
        root.Add(hint, flag=wx.LEFT | wx.RIGHT | wx.BOTTOM, border=8)

        # ---- Advanced options (collapsible) ----------------------------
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
            wx.StaticText(adv_win, label="Language code:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.language_code_ctrl = wx.TextCtrl(adv_win, size=(70, -1), name="dialogueLanguageCode")
        self.language_code_ctrl.SetHint("en, es, fr…")
        adv_grid.Add(self.language_code_ctrl, flag=wx.EXPAND)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Seed:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.seed_ctrl = wx.TextCtrl(adv_win, size=(110, -1), name="dialogueSeed")
        self.seed_ctrl.SetHint("0–4294967295")
        adv_grid.Add(self.seed_ctrl, flag=wx.EXPAND)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Text normalization:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.text_norm_choice = wx.ComboBox(
            adv_win,
            choices=["(default)", "auto", "on", "off"],
            style=wx.CB_READONLY,
            name="dialogueTextNorm",
        )
        self.text_norm_choice.SetSelection(0)
        adv_grid.Add(self.text_norm_choice, flag=wx.EXPAND)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Stability:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.stability_choice = wx.ComboBox(
            adv_win,
            choices=["(default)", "creative", "natural", "robust"],
            style=wx.CB_READONLY,
            name="dialogueStability",
        )
        self.stability_choice.SetSelection(0)
        self.stability_choice.SetToolTip("Eleven v3 emotional-range tuning")
        adv_grid.Add(self.stability_choice, flag=wx.EXPAND)

        adv_grid.Add(
            wx.StaticText(adv_win, label="Pronunciation dicts:"),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        self.pron_dicts_ctrl = wx.TextCtrl(adv_win, name="dialoguePronDicts")
        self.pron_dicts_ctrl.SetHint("dict_id:version_id, …")
        adv_grid.Add(self.pron_dicts_ctrl, flag=wx.EXPAND)
        # Fill remaining cells for alignment.
        adv_grid.Add(wx.StaticText(adv_win, label=""))
        adv_grid.Add(wx.StaticText(adv_win, label=""))

        adv_sizer = wx.BoxSizer(wx.VERTICAL)
        adv_sizer.Add(adv_grid, proportion=1, flag=wx.EXPAND | wx.ALL, border=4)
        adv_win.SetSizer(adv_sizer)
        root.Add(self.advanced_pane, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, border=8)

        # ---- Scrolled lines container -----------------------------------
        self.lines_scroll = wx.ScrolledWindow(self, style=wx.VSCROLL)
        self.lines_scroll.SetScrollRate(0, 10)
        self._lines_sizer = wx.BoxSizer(wx.VERTICAL)
        self.lines_scroll.SetSizer(self._lines_sizer)
        root.Add(self.lines_scroll, proportion=1, flag=wx.EXPAND | wx.ALL, border=8)

        # ---- Line management buttons -----------------------------------
        line_btns = wx.BoxSizer(wx.HORIZONTAL)
        self.add_line_btn = wx.Button(self, label="+ &Add line", name="dialogueAddLine")
        self.add_line_btn.Bind(wx.EVT_BUTTON, lambda _e: self.add_line())
        line_btns.Add(self.add_line_btn, flag=wx.RIGHT, border=6)

        self.clear_btn = wx.Button(self, label="Clear all", name="dialogueClear")
        self.clear_btn.Bind(wx.EVT_BUTTON, self.on_clear)
        line_btns.Add(self.clear_btn)
        root.Add(line_btns, flag=wx.LEFT | wx.RIGHT, border=8)

        # ---- Generate / Play / Save ------------------------------------
        actions = wx.BoxSizer(wx.HORIZONTAL)
        self.generate_btn = wx.Button(self, label="&Generate", name="dialogueGenerate")
        self.generate_btn.Bind(wx.EVT_BUTTON, self.on_generate)
        actions.Add(self.generate_btn, flag=wx.RIGHT, border=6)

        self.play_btn = wx.Button(self, label="&Play", name="dialoguePlay")
        self.play_btn.Bind(wx.EVT_BUTTON, self.on_play)
        self.play_btn.Disable()
        actions.Add(self.play_btn, flag=wx.RIGHT, border=6)

        self.save_btn = wx.Button(self, label="&Save As…", name="dialogueSave")
        self.save_btn.Bind(wx.EVT_BUTTON, self.on_save)
        self.save_btn.Disable()
        actions.Add(self.save_btn)
        root.Add(actions, flag=wx.ALL, border=8)

        self.status_text = wx.StaticText(self, label="", name="dialogueStatus")
        root.Add(self.status_text, flag=wx.LEFT | wx.BOTTOM, border=8)

        self.SetSizer(root)

    # ------------------------------------------------------------------
    # Voice loading
    # ------------------------------------------------------------------
    def _load_voices_async(self) -> None:
        api_key = storage.load_api_key()
        if not api_key:
            self.status_text.SetLabel("API key not configured (open Settings).")
            return

        def job_func() -> typing.Any:
            return voice_lib_api.get_user_voices(api_key=api_key)

        def on_complete(job: typing.Any) -> None:
            if job.error is not None or not job.result:
                wx.CallAfter(self.status_text.SetLabel, f"Voice load failed: {job.error}")
                return
            wx.CallAfter(self._on_voices_loaded, job.result)

        self.job_queue.submit(job_func, callback=on_complete)

    def _on_voices_loaded(self, voices: list[dict[str, typing.Any]]) -> None:
        self.available_voices = voices
        self.status_text.SetLabel(f"Loaded {len(voices)} voices")
        if not self._lines:
            # Seed with two default speaker lines so users see the pattern.
            self.add_line()
            self.add_line()

    # ------------------------------------------------------------------
    # Line management
    # ------------------------------------------------------------------
    def add_line(self, *, voice_id: str | None = None) -> None:
        if not self.available_voices:
            wx.MessageBox(
                "Voices are still loading. Please wait.",
                "Voices",
                wx.OK | wx.ICON_INFORMATION,
            )
            return
        line = _DialogueLine(
            self.lines_scroll,
            self.available_voices,
            self._remove_line,
            default_voice_id=voice_id,
        )
        self._lines.append(line)
        self._lines_sizer.Add(line, flag=wx.EXPAND | wx.BOTTOM, border=6)
        self.lines_scroll.FitInside()
        self.lines_scroll.Layout()

    def _remove_line(self, line: _DialogueLine) -> None:
        if line in self._lines:
            self._lines.remove(line)
            self._lines_sizer.Detach(line)
            line.Destroy()
            self.lines_scroll.FitInside()
            self.lines_scroll.Layout()

    def on_clear(self, _event: wx.Event) -> None:
        for line in list(self._lines):
            self._remove_line(line)

    # ------------------------------------------------------------------
    # Cross-tab voice routing
    # ------------------------------------------------------------------
    def use_voice(self, voice_id: str, _voice_name: str = "") -> None:
        """Called by the main window when another tab hands a voice here."""
        if not voice_id:
            return
        self.add_line(voice_id=voice_id)

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    def _collect_advanced(self) -> dict[str, typing.Any]:
        seed_raw = self.seed_ctrl.GetValue().strip()
        try:
            seed_val: int | None = int(seed_raw) if seed_raw else None
        except ValueError:
            seed_val = None

        norm = self.text_norm_choice.GetValue()
        norm_val = None if norm == "(default)" else norm

        stability = self.stability_choice.GetValue()
        settings_val: dict[str, typing.Any] | None = None
        if stability and stability != "(default)":
            settings_val = {"stability": stability}

        pron_raw = self.pron_dicts_ctrl.GetValue().strip()
        pron_val: list[dict[str, str]] | None = None
        if pron_raw:
            items: list[dict[str, str]] = []
            for entry in pron_raw.split(","):
                entry = entry.strip()
                if not entry:
                    continue
                if ":" in entry:
                    dict_id, version_id = entry.split(":", 1)
                    items.append(
                        {
                            "pronunciation_dictionary_id": dict_id.strip(),
                            "version_id": version_id.strip(),
                        }
                    )
                else:
                    items.append({"pronunciation_dictionary_id": entry})
            pron_val = items[:3] or None

        return {
            "language_code": self.language_code_ctrl.GetValue().strip() or None,
            "seed": seed_val,
            "apply_text_normalization": norm_val,
            "settings": settings_val,
            "pronunciation_dictionary_locators": pron_val,
        }

    def _collect_entries(self) -> list[dict[str, str]]:
        entries: list[dict[str, str]] = []
        for line in self._lines:
            text = line.text()
            vid = line.selected_voice_id()
            if not text or not vid:
                continue
            entries.append({"text": text, "voice_id": vid})
        return entries

    def on_generate(self, _event: wx.Event) -> None:
        entries = self._collect_entries()
        if not entries:
            wx.MessageBox(
                "Add at least one line with text and a voice.",
                "Dialogue",
                wx.OK | wx.ICON_WARNING,
            )
            return

        api_key = storage.load_api_key()
        if not api_key:
            wx.MessageBox(
                "API key not configured. Open Settings and add your API key.",
                "No API Key",
                wx.OK | wx.ICON_WARNING,
            )
            return

        model = self.model_choice.GetValue()
        output_format = self.format_choice.GetValue() or "mp3_44100_128"
        summary_prompt = " ".join(e["text"] for e in entries)

        advanced = self._collect_advanced()

        meta = {
            "kind": "dialogue",
            "model": model,
            "output_format": output_format,
            "lines": entries,
            "advanced": {k: v for k, v in advanced.items() if v is not None},
        }

        suffix = ".wav" if output_format.startswith(("pcm", "wav")) else ".mp3"
        audio_path, _ = naming.next_asset_path(
            "dialogue", summary_prompt or "dialogue", suffix, meta=meta
        )

        self.generate_btn.Disable()
        self.play_btn.Disable()
        self.save_btn.Disable()
        self.status_text.SetLabel("Generating dialogue…")

        def job_func() -> typing.Any:
            audio_bytes, _ = dialogue_api.generate_dialogue(
                entries=entries,
                model=model,
                output_format=output_format,
                api_key=api_key,
                **{k: v for k, v in advanced.items() if v is not None},
            )
            with open(audio_path, "wb") as fh:
                fh.write(audio_bytes)
            return {"path": audio_path}

        def on_complete(job: typing.Any) -> None:
            if job.error is not None:
                wx.CallAfter(self._on_job_failed, str(job.error))
                return
            result = job.result or {}
            wx.CallAfter(self._on_job_success, result.get("path"))

        self.job_queue.submit(job_func, callback=on_complete)

    def _on_job_failed(self, message: str) -> None:
        self.status_text.SetLabel(f"Failed: {message}")
        wx.MessageBox(f"Dialogue generation failed: {message}", "Error", wx.OK | wx.ICON_ERROR)
        self.generate_btn.Enable()

    def _on_job_success(self, path: str | None) -> None:
        self.latest_audio_path = path
        self.status_text.SetLabel(f"Saved: {os.path.basename(path or '')}")
        self.generate_btn.Enable()
        if path:
            self.play_btn.Enable()
            self.save_btn.Enable()

    # ------------------------------------------------------------------
    # Playback / save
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
            "Save dialogue as",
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
