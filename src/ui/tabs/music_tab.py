"""Music generation tab with a composition plan editor.

Music editors use the SDK's composition plan extensively — it returns a
structured ``MusicPrompt`` object containing ``positive_global_styles``,
``negative_global_styles`` and a list of ``sections``. This tab surfaces
all of those so users can:

- Create a plan from a prompt,
- Edit the plan (sections, styles),
- Save/load the plan to disk,
- Compose audio from a prompt OR a plan,
- Remix an existing plan (passing it as ``source_composition_plan``),
- Toggle instrumental mode.

Power users still have an "Advanced JSON" pane where they can paste any
raw JSON — changes sync back into the structured editor on save.
"""

from __future__ import annotations

import json
import os
import typing

import wx

from api import music as music_api
from api.models import selector_choices
from config import naming, storage
from ui.audio_player import play_file, play_music, stop_music


def _blank_plan() -> dict[str, typing.Any]:
    return {
        "positive_global_styles": [],
        "negative_global_styles": [],
        "sections": [],
    }


class MusicPanel(wx.Panel):
    def __init__(
        self,
        parent: wx.Window,
        job_queue: typing.Any,
        logger: typing.Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self.job_queue = job_queue
        self.logger = logger
        self.latest_audio_path: str | None = None
        self.current_plan: dict[str, typing.Any] = _blank_plan()

        self._build_ui()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = wx.BoxSizer(wx.VERTICAL)

        # ---- Prompt + duration ------------------------------------------
        root.Add(
            wx.StaticText(self, label="Music &prompt:", name="musicPromptLabel"),
            flag=wx.LEFT | wx.TOP,
            border=6,
        )
        self.prompt_ctrl = wx.TextCtrl(
            self, style=wx.TE_MULTILINE, size=(-1, 80), name="musicPromptInput"
        )
        root.Add(self.prompt_ctrl, flag=wx.EXPAND | wx.ALL, border=6)

        row1 = wx.BoxSizer(wx.HORIZONTAL)
        row1.Add(
            wx.StaticText(self, label="Length (ms):"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.length_ctrl = wx.TextCtrl(self, value="30000", size=(90, -1), name="musicLength")
        row1.Add(self.length_ctrl, flag=wx.RIGHT, border=12)

        row1.Add(
            wx.StaticText(self, label="Model:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.model_choice = wx.ComboBox(
            self,
            choices=selector_choices("music"),
            style=wx.CB_READONLY,
            name="musicModel",
        )
        self.model_choice.SetSelection(0)
        row1.Add(self.model_choice, flag=wx.RIGHT, border=12)

        self.instrumental_chk = wx.CheckBox(
            self, label="Force &instrumental", name="musicInstrumental"
        )
        row1.Add(self.instrumental_chk, flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=12)

        self.respect_sections_chk = wx.CheckBox(
            self, label="Respect section durations", name="musicRespectSections"
        )
        self.respect_sections_chk.SetValue(True)
        row1.Add(self.respect_sections_chk, flag=wx.ALIGN_CENTER_VERTICAL)

        root.Add(row1, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, border=6)

        row2 = wx.BoxSizer(wx.HORIZONTAL)
        self.store_inpainting_chk = wx.CheckBox(
            self, label="Store for &inpainting", name="musicStoreInpainting"
        )
        self.store_inpainting_chk.SetToolTip(
            "Persist the generation server-side for later inpainting (enterprise only)"
        )
        row2.Add(self.store_inpainting_chk, flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=16)

        self.c2pa_chk = wx.CheckBox(
            self, label="Sign with &C2PA", name="musicSignC2pa"
        )
        self.c2pa_chk.SetToolTip("Sign MP3 output with C2PA provenance metadata")
        row2.Add(self.c2pa_chk, flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=16)

        row2.Add(
            wx.StaticText(self, label="Seed:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.seed_ctrl = wx.TextCtrl(self, value="", size=(90, -1), name="musicSeed")
        self.seed_ctrl.SetToolTip("Optional integer for reproducible generation")
        row2.Add(self.seed_ctrl, flag=wx.ALIGN_CENTER_VERTICAL)

        root.Add(row2, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, border=6)

        # ---- Plan editor -----------------------------------------------
        plan_box = wx.StaticBoxSizer(
            wx.StaticBox(self, label="Composition plan editor"), wx.VERTICAL
        )

        styles_row = wx.BoxSizer(wx.HORIZONTAL)
        styles_row.Add(
            wx.StaticText(self, label="Positive styles (comma-separated):"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.positive_styles_ctrl = wx.TextCtrl(self, name="musicPositiveStyles")
        styles_row.Add(self.positive_styles_ctrl, proportion=1, flag=wx.EXPAND)
        plan_box.Add(styles_row, flag=wx.EXPAND | wx.ALL, border=4)

        neg_row = wx.BoxSizer(wx.HORIZONTAL)
        neg_row.Add(
            wx.StaticText(self, label="Negative styles (comma-separated):"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.negative_styles_ctrl = wx.TextCtrl(self, name="musicNegativeStyles")
        neg_row.Add(self.negative_styles_ctrl, proportion=1, flag=wx.EXPAND)
        plan_box.Add(neg_row, flag=wx.EXPAND | wx.ALL, border=4)

        plan_box.Add(
            wx.StaticText(self, label="Sections:"),
            flag=wx.LEFT | wx.TOP,
            border=4,
        )
        self.sections_list = wx.ListCtrl(
            self,
            style=wx.LC_REPORT | wx.LC_SINGLE_SEL,
            size=(-1, 140),
            name="musicSections",
        )
        self.sections_list.InsertColumn(0, "Name", width=140)
        self.sections_list.InsertColumn(1, "Duration (ms)", width=110)
        self.sections_list.InsertColumn(2, "Styles", width=360)
        plan_box.Add(self.sections_list, flag=wx.EXPAND | wx.ALL, border=4)

        section_btns = wx.BoxSizer(wx.HORIZONTAL)
        add_s = wx.Button(self, label="Add section", name="musicSectionAdd")
        add_s.Bind(wx.EVT_BUTTON, self.on_add_section)
        section_btns.Add(add_s, flag=wx.RIGHT, border=4)

        edit_s = wx.Button(self, label="Edit", name="musicSectionEdit")
        edit_s.Bind(wx.EVT_BUTTON, self.on_edit_section)
        section_btns.Add(edit_s, flag=wx.RIGHT, border=4)

        del_s = wx.Button(self, label="Delete", name="musicSectionDelete")
        del_s.Bind(wx.EVT_BUTTON, self.on_delete_section)
        section_btns.Add(del_s, flag=wx.RIGHT, border=12)

        plan_box.Add(section_btns, flag=wx.LEFT | wx.BOTTOM, border=4)

        plan_io = wx.BoxSizer(wx.HORIZONTAL)
        for label, handler, name in (
            ("Create plan from prompt", self.on_create_plan, "musicPlanCreate"),
            ("Load plan…", self.on_load_plan, "musicPlanLoad"),
            ("Save plan…", self.on_save_plan, "musicPlanSave"),
            ("Remix from current plan", self.on_remix_plan, "musicPlanRemix"),
        ):
            btn = wx.Button(self, label=label, name=name)
            btn.Bind(wx.EVT_BUTTON, handler)
            plan_io.Add(btn, flag=wx.RIGHT, border=4)
        plan_box.Add(plan_io, flag=wx.LEFT | wx.BOTTOM, border=4)

        root.Add(plan_box, flag=wx.EXPAND | wx.ALL, border=6)

        # ---- Advanced JSON (collapsible) --------------------------------
        self.advanced_toggle = wx.CheckBox(self, label="Show advanced JSON")
        self.advanced_toggle.Bind(wx.EVT_CHECKBOX, self._on_advanced_toggle)
        root.Add(self.advanced_toggle, flag=wx.LEFT, border=6)

        self.advanced_json = wx.TextCtrl(
            self, style=wx.TE_MULTILINE, size=(-1, 120), name="musicPlanJson"
        )
        self.advanced_json.Hide()
        root.Add(self.advanced_json, flag=wx.EXPAND | wx.ALL, border=6)

        # ---- Action buttons --------------------------------------------
        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.generate_btn = wx.Button(self, label="&Compose music", name="musicGenerate")
        self.generate_btn.Bind(wx.EVT_BUTTON, self.on_generate)
        btn_row.Add(self.generate_btn, flag=wx.RIGHT, border=6)

        self.play_btn = wx.Button(self, label="&Play", name="musicPlay")
        self.play_btn.Bind(wx.EVT_BUTTON, self.on_play)
        self.play_btn.Disable()
        btn_row.Add(self.play_btn, flag=wx.RIGHT, border=6)

        self.play_bg_btn = wx.Button(self, label="Play &looping", name="musicPlayBg")
        self.play_bg_btn.Bind(wx.EVT_BUTTON, self.on_play_bg)
        self.play_bg_btn.Disable()
        btn_row.Add(self.play_bg_btn, flag=wx.RIGHT, border=6)

        self.stop_btn = wx.Button(self, label="Stop loop", name="musicStopBg")
        self.stop_btn.Bind(wx.EVT_BUTTON, self.on_stop_bg)
        self.stop_btn.Disable()
        btn_row.Add(self.stop_btn, flag=wx.RIGHT, border=6)

        self.save_btn = wx.Button(self, label="&Save as…", name="musicSave")
        self.save_btn.Bind(wx.EVT_BUTTON, self.on_save)
        self.save_btn.Disable()
        btn_row.Add(self.save_btn)

        root.Add(btn_row, flag=wx.ALL, border=6)

        self.status = wx.StaticText(self, label="", name="musicStatus")
        root.Add(self.status, flag=wx.LEFT | wx.BOTTOM, border=6)

        self.SetSizer(root)

    # ------------------------------------------------------------------
    # Plan <-> UI sync
    # ------------------------------------------------------------------
    def _plan_from_ui(self) -> dict[str, typing.Any]:
        plan = {
            "positive_global_styles": [
                s.strip() for s in self.positive_styles_ctrl.GetValue().split(",") if s.strip()
            ],
            "negative_global_styles": [
                s.strip() for s in self.negative_styles_ctrl.GetValue().split(",") if s.strip()
            ],
            "sections": list(self.current_plan.get("sections", [])),
        }
        self.current_plan = plan
        return plan

    def _plan_to_ui(self, plan: typing.Mapping[str, typing.Any]) -> None:
        self.current_plan = {
            "positive_global_styles": list(plan.get("positive_global_styles", []) or []),
            "negative_global_styles": list(plan.get("negative_global_styles", []) or []),
            "sections": list(plan.get("sections", []) or []),
        }
        self.positive_styles_ctrl.SetValue(", ".join(self.current_plan["positive_global_styles"]))
        self.negative_styles_ctrl.SetValue(", ".join(self.current_plan["negative_global_styles"]))
        self._refresh_sections_list()
        try:
            self.advanced_json.SetValue(json.dumps(self.current_plan, indent=2))
        except Exception:  # noqa: BLE001
            self.advanced_json.SetValue("")

    def _refresh_sections_list(self) -> None:
        self.sections_list.DeleteAllItems()
        for sec in self.current_plan.get("sections", []):
            if not isinstance(sec, dict):
                continue
            name = str(sec.get("section_name") or sec.get("name") or "")
            duration = sec.get("duration_ms") or sec.get("duration") or ""
            styles_list = sec.get("positive_local_styles") or sec.get("styles") or []
            if isinstance(styles_list, (list, tuple)):
                styles = ", ".join(str(s) for s in styles_list)
            else:
                styles = str(styles_list)
            idx = self.sections_list.InsertItem(self.sections_list.GetItemCount(), name)
            self.sections_list.SetItem(idx, 1, str(duration))
            self.sections_list.SetItem(idx, 2, styles)

    def _on_advanced_toggle(self, _event: wx.Event) -> None:
        if self.advanced_toggle.GetValue():
            self.advanced_json.SetValue(json.dumps(self._plan_from_ui(), indent=2))
            self.advanced_json.Show()
        else:
            # Sync advanced JSON back into structured editor.
            raw = self.advanced_json.GetValue().strip()
            if raw:
                try:
                    self._plan_to_ui(json.loads(raw))
                except Exception as exc:  # noqa: BLE001
                    wx.MessageBox(
                        f"Advanced JSON is not valid:\n{exc}", "Plan JSON", wx.OK | wx.ICON_WARNING
                    )
                    return
            self.advanced_json.Hide()
        self.Layout()

    # ------------------------------------------------------------------
    # Section editing
    # ------------------------------------------------------------------
    def _prompt_section(
        self, initial: dict[str, typing.Any] | None = None
    ) -> dict[str, typing.Any] | None:
        initial = initial or {}
        dlg = wx.Dialog(self, title="Section", size=(400, 280))
        panel = wx.Panel(dlg)
        grid = wx.FlexGridSizer(5, 2, 6, 6)
        grid.AddGrowableCol(1, 1)

        def _add(label: str, field: wx.TextCtrl) -> None:
            grid.Add(wx.StaticText(panel, label=label), flag=wx.ALIGN_CENTER_VERTICAL)
            grid.Add(field, flag=wx.EXPAND)

        initial_lines = initial.get("lines") or initial.get("lyrics") or ""
        if isinstance(initial_lines, (list, tuple)):
            initial_lines = "\n".join(str(x) for x in initial_lines)

        name_ctrl = wx.TextCtrl(panel, value=str(initial.get("section_name") or initial.get("name") or ""))
        duration_ctrl = wx.TextCtrl(panel, value=str(initial.get("duration_ms") or initial.get("duration") or ""))
        styles_ctrl = wx.TextCtrl(
            panel,
            value=", ".join(initial.get("positive_local_styles") or initial.get("styles") or []),
        )
        neg_styles_ctrl = wx.TextCtrl(
            panel,
            value=", ".join(initial.get("negative_local_styles") or []),
        )
        lyrics_ctrl = wx.TextCtrl(
            panel,
            value=str(initial_lines),
            style=wx.TE_MULTILINE,
            size=(-1, 60),
        )

        _add("Name:", name_ctrl)
        _add("Duration (ms):", duration_ctrl)
        _add("Styles (comma-separated):", styles_ctrl)
        _add("Negative styles (comma-separated):", neg_styles_ctrl)
        _add("Lyrics / lines (one per line):", lyrics_ctrl)

        btns = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)

        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(grid, proportion=1, flag=wx.ALL | wx.EXPAND, border=8)
        panel.SetSizer(outer)

        panel_sizer = wx.BoxSizer(wx.VERTICAL)
        panel_sizer.Add(panel, proportion=1, flag=wx.EXPAND)
        panel_sizer.Add(btns, flag=wx.ALL | wx.ALIGN_RIGHT, border=8)
        dlg.SetSizer(panel_sizer)

        try:
            if dlg.ShowModal() != wx.ID_OK:
                return None
            styles_val = [s.strip() for s in styles_ctrl.GetValue().split(",") if s.strip()]
            neg_styles_val = [s.strip() for s in neg_styles_ctrl.GetValue().split(",") if s.strip()]
            try:
                duration_ms = int(duration_ctrl.GetValue().strip() or 0)
            except ValueError:
                duration_ms = 0
            return {
                "section_name": name_ctrl.GetValue().strip() or "section",
                "duration_ms": duration_ms,
                "positive_local_styles": styles_val,
                "negative_local_styles": neg_styles_val,
                "lines": [ln for ln in lyrics_ctrl.GetValue().splitlines()],
            }
        finally:
            dlg.Destroy()

    def on_add_section(self, _event: wx.Event) -> None:
        section = self._prompt_section()
        if section is None:
            return
        self.current_plan.setdefault("sections", []).append(section)
        self._refresh_sections_list()

    def on_edit_section(self, _event: wx.Event) -> None:
        idx = self.sections_list.GetFirstSelected()
        if idx < 0:
            return
        sections = self.current_plan.get("sections", [])
        if idx >= len(sections):
            return
        updated = self._prompt_section(sections[idx])
        if updated is None:
            return
        sections[idx] = updated
        self._refresh_sections_list()

    def on_delete_section(self, _event: wx.Event) -> None:
        idx = self.sections_list.GetFirstSelected()
        if idx < 0:
            return
        sections = self.current_plan.get("sections", [])
        if idx < len(sections):
            sections.pop(idx)
            self._refresh_sections_list()

    # ------------------------------------------------------------------
    # Plan operations
    # ------------------------------------------------------------------
    def _get_api_key(self) -> str:
        api_key = storage.load_api_key()
        if not api_key:
            raise RuntimeError("API key not configured")
        return api_key

    def _duration_seconds(self) -> float:
        try:
            return max(0.5, int(self.length_ctrl.GetValue().strip()) / 1000.0)
        except Exception:
            return 30.0

    def on_create_plan(self, _event: wx.Event) -> None:
        prompt = self.prompt_ctrl.GetValue().strip()
        if not prompt:
            wx.MessageBox("Enter a prompt first.", "Validation", wx.OK | wx.ICON_WARNING)
            return
        try:
            api_key = self._get_api_key()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return
        self.status.SetLabel("Creating composition plan…")

        def job_func() -> typing.Any:
            return music_api.create_composition_plan(
                prompt=prompt,
                duration_seconds=self._duration_seconds(),
                model=self.model_choice.GetValue(),
                api_key=api_key,
            )

        def on_complete(job: typing.Any) -> None:
            if job.error is not None or not job.result:
                wx.CallAfter(self.status.SetLabel, f"Plan failed: {job.error}")
                return
            wx.CallAfter(self._on_plan_loaded, job.result)

        self.job_queue.submit(job_func, callback=on_complete)

    def _on_plan_loaded(self, plan: typing.Mapping[str, typing.Any]) -> None:
        self._plan_to_ui(plan)
        self.status.SetLabel(
            f"Plan loaded: {len(self.current_plan.get('sections', []))} section(s)"
        )

    def on_remix_plan(self, _event: wx.Event) -> None:
        plan = self._plan_from_ui()
        if not plan.get("sections") and not plan.get("positive_global_styles"):
            wx.MessageBox("No plan to remix yet.", "Remix", wx.OK | wx.ICON_WARNING)
            return
        prompt = self.prompt_ctrl.GetValue().strip() or "remix"
        try:
            api_key = self._get_api_key()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return
        self.status.SetLabel("Remixing plan…")

        def job_func() -> typing.Any:
            return music_api.create_composition_plan(
                prompt=prompt,
                duration_seconds=self._duration_seconds(),
                source_composition_plan=plan,
                model=self.model_choice.GetValue(),
                api_key=api_key,
            )

        def on_complete(job: typing.Any) -> None:
            if job.error is not None or not job.result:
                wx.CallAfter(self.status.SetLabel, f"Remix failed: {job.error}")
                return
            wx.CallAfter(self._on_plan_loaded, job.result)

        self.job_queue.submit(job_func, callback=on_complete)

    def on_load_plan(self, _event: wx.Event) -> None:
        dlg = wx.FileDialog(
            self,
            "Load composition plan",
            wildcard="JSON files (*.json)|*.json|All files|*.*",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            try:
                plan = music_api.load_plan(dlg.GetPath())
                self._plan_to_ui(plan)
                self.status.SetLabel(f"Loaded plan: {os.path.basename(dlg.GetPath())}")
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(f"Could not load plan: {exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            dlg.Destroy()

    def on_save_plan(self, _event: wx.Event) -> None:
        plan = self._plan_from_ui()
        default_prompt = self.prompt_ctrl.GetValue().strip() or "plan"
        default_name = naming.slugify(default_prompt) + ".plan.json"
        dlg = wx.FileDialog(
            self,
            "Save composition plan",
            defaultFile=default_name,
            wildcard="JSON files (*.json)|*.json",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            try:
                music_api.save_plan(dlg.GetPath(), plan)
                self.status.SetLabel(f"Saved plan: {os.path.basename(dlg.GetPath())}")
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(f"Could not save plan: {exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            dlg.Destroy()

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    def on_generate(self, _event: wx.Event) -> None:
        prompt = self.prompt_ctrl.GetValue().strip()
        plan = self._plan_from_ui()
        use_plan = bool(plan.get("sections")) or bool(plan.get("positive_global_styles"))
        if not use_plan and not prompt:
            wx.MessageBox(
                "Enter a prompt or build a composition plan first.",
                "Validation",
                wx.OK | wx.ICON_WARNING,
            )
            return

        try:
            api_key = self._get_api_key()
        except RuntimeError:
            wx.MessageBox("API key not configured.", "No API Key", wx.OK | wx.ICON_WARNING)
            return

        duration_seconds = self._duration_seconds()
        model = self.model_choice.GetValue()
        force_instrumental = self.instrumental_chk.GetValue()
        respect_sections = self.respect_sections_chk.GetValue()
        store_for_inpainting = self.store_inpainting_chk.GetValue() or None
        sign_with_c2pa = self.c2pa_chk.GetValue() or None
        try:
            seed_val = int(self.seed_ctrl.GetValue().strip()) if self.seed_ctrl.GetValue().strip() else None
        except ValueError:
            seed_val = None

        meta = {
            "kind": "music",
            "prompt": prompt,
            "model": model,
            "duration_seconds": duration_seconds,
            "force_instrumental": force_instrumental,
            "respect_sections_durations": respect_sections,
            "store_for_inpainting": bool(store_for_inpainting),
            "sign_with_c2pa": bool(sign_with_c2pa),
            "seed": seed_val,
            "composition_plan": plan if use_plan else None,
        }
        prompt_for_name = prompt or ", ".join(plan.get("positive_global_styles", [])) or "music"
        audio_path, _ = naming.next_asset_path("music", prompt_for_name, ".mp3", meta=meta)

        self.generate_btn.Disable()
        self.play_btn.Disable()
        self.play_bg_btn.Disable()
        self.save_btn.Disable()
        self.status.SetLabel("Composing…")
        self.logger(f"Music job: model={model} use_plan={use_plan}")

        def job_func() -> typing.Any:
            audio_bytes = music_api.generate_music(
                prompt=None if use_plan else prompt,
                composition_plan=plan if use_plan else None,
                duration_seconds=duration_seconds,
                force_instrumental=force_instrumental,
                respect_sections_durations=respect_sections,
                model=model,
                api_key=api_key,
                store_for_inpainting=store_for_inpainting,
                sign_with_c2pa=sign_with_c2pa,
                seed=seed_val,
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
        self.status.SetLabel(f"Failed: {message}")
        wx.MessageBox(f"Music generation failed: {message}", "Error", wx.OK | wx.ICON_ERROR)
        self.generate_btn.Enable()

    def _on_job_success(self, path: str | None) -> None:
        self.latest_audio_path = path
        self.status.SetLabel(f"Saved: {os.path.basename(path or '')}")
        self.generate_btn.Enable()
        if path:
            self.play_btn.Enable()
            self.play_bg_btn.Enable()
            self.save_btn.Enable()

    # ------------------------------------------------------------------
    def on_play(self, _event: wx.Event) -> None:
        if not self.latest_audio_path or not os.path.exists(self.latest_audio_path):
            wx.MessageBox("Nothing to play — compose first.", "Not found", wx.OK | wx.ICON_WARNING)
            return
        try:
            play_file(self.latest_audio_path)
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(f"Failed to play: {exc}", "Error", wx.OK | wx.ICON_ERROR)

    def on_play_bg(self, _event: wx.Event) -> None:
        if not self.latest_audio_path or not os.path.exists(self.latest_audio_path):
            wx.MessageBox("Nothing to loop — compose first.", "Not found", wx.OK | wx.ICON_WARNING)
            return
        try:
            play_music(self.latest_audio_path, loop=True)
            self.stop_btn.Enable()
            self.play_bg_btn.Disable()
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(f"Failed to start loop: {exc}", "Error", wx.OK | wx.ICON_ERROR)

    def on_stop_bg(self, _event: wx.Event) -> None:
        try:
            stop_music()
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(f"Failed to stop: {exc}", "Error", wx.OK | wx.ICON_ERROR)
        self.stop_btn.Disable()
        self.play_bg_btn.Enable()

    def on_save(self, _event: wx.Event) -> None:
        if not self.latest_audio_path or not os.path.exists(self.latest_audio_path):
            wx.MessageBox("Nothing to save — compose first.", "Not found", wx.OK | wx.ICON_WARNING)
            return
        dlg = wx.FileDialog(
            self,
            "Save music as",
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
