"""Sound Effects (SFX) tab.

Sound designers need:
- Meaningful filenames (derived from the prompt) with per-prompt counters
  so generated variants group naturally.
- Multiple takes per prompt — one click, N outputs, numbered consistently.
- A loop flag that asks the SDK for a seamless ambience bed.
- A choice of output format (mp3 / wav / ogg-pcm).
- A metadata JSON sidecar for every render.
"""

from __future__ import annotations

import os
import typing

import wx

from api import sfx as sfx_api
from api.models import LATEST
from config import naming, storage
from ui.audio_player import play_file
from ui.media_controls import MediaControls


_FORMAT_CHOICES = [
    ("mp3 (128 kbps)", "mp3_44100_128", ".mp3"),
    ("mp3 (192 kbps)", "mp3_44100_192", ".mp3"),
    ("wav (44.1k)", "wav_44100", ".wav"),
    ("pcm (44.1k)", "pcm_44100", ".pcm"),
]


class SfxPanel(wx.Panel):
    def __init__(
        self,
        parent: wx.Window,
        job_queue: typing.Any,
        logger: typing.Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self.job_queue = job_queue
        self.logger = logger
        self.latest_audio_path: typing.Optional[str] = None
        self.generated_paths: typing.List[str] = []

        self._build_ui()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        sizer = wx.BoxSizer(wx.VERTICAL)

        sizer.Add(
            wx.StaticText(
                self,
                label="&SFX prompt (describe the sound you want):",
                name="sfxPromptLabel",
            ),
            flag=wx.LEFT | wx.TOP,
            border=6,
        )
        self.prompt_ctrl = wx.TextCtrl(
            self, style=wx.TE_MULTILINE, size=(-1, 120), name="sfxPromptInput"
        )
        sizer.Add(self.prompt_ctrl, flag=wx.EXPAND | wx.ALL, border=6)

        # Parameters row ------------------------------------------------
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(
            wx.StaticText(self, label="Duration (s):"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=4,
        )
        self.duration_ctrl = wx.TextCtrl(self, value="", size=(60, -1), name="sfxDuration")
        self.duration_ctrl.SetToolTip("Leave blank to let the model decide")
        row.Add(self.duration_ctrl, flag=wx.RIGHT, border=12)

        row.Add(
            wx.StaticText(self, label="Takes:"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=4,
        )
        self.count_ctrl = wx.SpinCtrl(self, value="1", min=1, max=10, size=(60, -1), name="sfxCount")
        row.Add(self.count_ctrl, flag=wx.RIGHT, border=12)

        row.Add(
            wx.StaticText(self, label="Prompt influence:"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=4,
        )
        self.influence_choice = wx.ComboBox(
            self,
            choices=["default", "low (looser)", "high (strict)"],
            style=wx.CB_READONLY,
            name="sfxInfluence",
        )
        self.influence_choice.SetSelection(0)
        row.Add(self.influence_choice, flag=wx.RIGHT, border=12)

        row.Add(
            wx.StaticText(self, label="Format:"),
            flag=wx.RIGHT | wx.ALIGN_CENTER_VERTICAL,
            border=4,
        )
        self.format_choice = wx.ComboBox(
            self,
            choices=[label for label, _, _ in _FORMAT_CHOICES],
            style=wx.CB_READONLY,
            name="sfxFormat",
        )
        self.format_choice.SetSelection(0)
        row.Add(self.format_choice, flag=wx.RIGHT, border=12)

        self.loop_chk = wx.CheckBox(self, label="Seamless &loop", name="sfxLoop")
        self.loop_chk.SetToolTip("Ask the model to produce a loopable ambience bed")
        row.Add(self.loop_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        sizer.Add(row, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=6)

        self.controls = MediaControls(
            self,
            on_generate=self.on_generate,
            on_play=self.on_play,
            on_save=self.on_save,
            show_play=True,
            show_play_sfx=False,
            show_play_music=False,
            show_generate=True,
            show_save=True,
        )
        sizer.Add(self.controls, flag=wx.ALL, border=6)

        # Status / recent-takes list -----------------------------------
        self.status = wx.StaticText(self, label="", name="sfxStatus")
        sizer.Add(self.status, flag=wx.LEFT | wx.BOTTOM, border=6)

        sizer.Add(
            wx.StaticText(self, label="Recent takes (double-click to play):"),
            flag=wx.LEFT,
            border=6,
        )
        self.takes_list = wx.ListBox(self, choices=[], style=wx.LB_SINGLE, name="sfxTakes")
        self.takes_list.Bind(wx.EVT_LISTBOX_DCLICK, self._on_take_activated)
        sizer.Add(self.takes_list, proportion=1, flag=wx.EXPAND | wx.ALL, border=6)

        self.SetSizer(sizer)

    # ------------------------------------------------------------------
    def _resolve_format(self) -> typing.Tuple[str, str]:
        idx = self.format_choice.GetSelection()
        if idx == wx.NOT_FOUND:
            idx = 0
        _, fmt, suffix = _FORMAT_CHOICES[idx]
        return fmt, suffix

    def _resolve_influence(self) -> typing.Optional[float]:
        value = self.influence_choice.GetValue() if hasattr(self, "influence_choice") else ""
        if value.startswith("low"):
            return 0.3
        if value.startswith("high"):
            return 0.9
        return None

    # ------------------------------------------------------------------
    def on_generate(self, _event: wx.Event) -> None:
        prompt = self.prompt_ctrl.GetValue().strip()
        if not prompt:
            wx.MessageBox(
                "Enter a prompt to describe the sound.",
                "Validation",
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

        duration_val = self.duration_ctrl.GetValue().strip()
        try:
            duration_seconds = float(duration_val) if duration_val else None
        except ValueError:
            wx.MessageBox("Duration must be a number.", "Validation", wx.OK | wx.ICON_WARNING)
            return

        count = self.count_ctrl.GetValue()
        influence = self._resolve_influence()
        output_format, suffix = self._resolve_format()
        loop = self.loop_chk.GetValue()
        model_id = LATEST["sfx"]

        self.controls.disable_all()
        self.status.SetLabel(f"Rendering {count} take(s)…")
        self.logger(f"SFX job: prompt={prompt!r} takes={count}")

        def job_func() -> typing.Any:
            results: typing.List[str] = []
            errors: typing.List[str] = []
            for idx in range(count):
                try:
                    audio_bytes, _ = sfx_api.generate_sfx(
                        text=prompt,
                        duration_seconds=duration_seconds,
                        prompt_influence=influence,
                        loop=loop if loop else None,
                        output_format=output_format,
                        model_id=model_id,
                        api_key=api_key,
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(str(exc))
                    continue

                meta = {
                    "kind": "sfx",
                    "prompt": prompt,
                    "model": model_id,
                    "duration_seconds": duration_seconds,
                    "prompt_influence": influence,
                    "loop": bool(loop),
                    "output_format": output_format,
                    "take": idx + 1,
                    "of": count,
                }
                path, _ = naming.next_asset_path("sounds", prompt, suffix, meta=meta)
                with open(path, "wb") as fh:
                    fh.write(audio_bytes)
                results.append(path)
            return {"paths": results, "errors": errors}

        def on_complete(job: typing.Any) -> None:
            if job.error is not None:
                wx.CallAfter(self._on_job_failed, str(job.error))
                return
            result = job.result or {}
            wx.CallAfter(self._on_job_success, result.get("paths", []), result.get("errors", []))

        self.job_queue.submit(job_func, callback=on_complete)

    def _on_job_failed(self, message: str) -> None:
        self.status.SetLabel(f"Failed: {message}")
        wx.MessageBox(f"SFX generation failed: {message}", "Error", wx.OK | wx.ICON_ERROR)
        self.controls.generate_btn.Enable()

    def _on_job_success(self, paths: typing.List[str], errors: typing.List[str]) -> None:
        self.controls.generate_btn.Enable()
        if not paths:
            self.status.SetLabel("No takes were generated.")
            if errors:
                wx.MessageBox("\n".join(errors), "SFX errors", wx.OK | wx.ICON_ERROR)
            return
        self.generated_paths.extend(paths)
        self.latest_audio_path = paths[-1]
        for path in paths:
            self.takes_list.Append(os.path.basename(path))
        self.controls.enable_playback_controls()
        msg = f"Saved {len(paths)} take(s) to sounds/ — latest: {os.path.basename(self.latest_audio_path)}"
        self.status.SetLabel(msg)
        self.logger(msg)
        if errors:
            self.logger(f"SFX errors (non-fatal): {errors}")

    # ------------------------------------------------------------------
    def _on_take_activated(self, event: wx.CommandEvent) -> None:
        idx = event.GetSelection()
        if 0 <= idx < len(self.generated_paths):
            path = self.generated_paths[idx]
            try:
                play_file(path)
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(f"Failed to play: {exc}", "Error", wx.OK | wx.ICON_ERROR)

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
            "Save SFX as",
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
