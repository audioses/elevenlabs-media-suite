"""Voice Library / Voice Discovery tab.

Supports both "My voices" and the public shared library with rich
filters (gender, age, accent, language, use cases), in-place preview
playback, and a one-click "Use in …" router that hands the selected
voice to another tab (TTS or Dialogue).
"""

from __future__ import annotations

import os
import tempfile
import typing

import wx

from api import voice_library as voice_lib_api
from config import storage
from ui.audio_player import play_file, stop_all as _audio_stop_all


_GENDERS = ["all", "male", "female", "neutral"]
_AGES = ["all", "young", "middle_aged", "old"]


class VoiceLibraryPanel(wx.Panel):
    def __init__(self, parent: wx.Window, client: typing.Any, job_queue: typing.Any) -> None:
        super().__init__(parent)
        self.client = client
        self.job_queue = job_queue
        self.user_voices: typing.List[typing.Dict[str, typing.Any]] = []
        self.shared_voices: typing.List[typing.Dict[str, typing.Any]] = []
        self.selected_voice: typing.Optional[typing.Dict[str, typing.Any]] = None
        self._preview_cache: typing.Dict[str, str] = {}
        # Shared-library pagination state.
        self._shared_filters: typing.Dict[str, typing.Any] = {}
        self._shared_page: int = 0
        self._shared_has_more: bool = False

        self._build_ui()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = wx.BoxSizer(wx.VERTICAL)

        # ---- Source toggle ---------------------------------------------
        src_row = wx.BoxSizer(wx.HORIZONTAL)
        self.mine_rb = wx.RadioButton(self, label="&My voices", style=wx.RB_GROUP, name="voiceLibraryMine")
        self.shared_rb = wx.RadioButton(self, label="&Public library", name="voiceLibraryShared")
        self.mine_rb.Bind(wx.EVT_RADIOBUTTON, self._on_source_change)
        self.shared_rb.Bind(wx.EVT_RADIOBUTTON, self._on_source_change)
        src_row.Add(self.mine_rb, flag=wx.RIGHT, border=12)
        src_row.Add(self.shared_rb)
        root.Add(src_row, flag=wx.ALL, border=6)

        # ---- Filters ---------------------------------------------------
        filter_box = wx.StaticBoxSizer(wx.StaticBox(self, label="Search filters"), wx.VERTICAL)

        top = wx.BoxSizer(wx.HORIZONTAL)
        top.Add(
            wx.StaticText(self, label="&Search:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.search_ctrl = wx.TextCtrl(
            self, style=wx.TE_PROCESS_ENTER, name="voiceLibrarySearch"
        )
        self.search_ctrl.SetToolTip("Press Enter to search")
        top.Add(self.search_ctrl, proportion=1, flag=wx.RIGHT, border=8)

        top.Add(
            wx.StaticText(self, label="Sort:"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=4,
        )
        self.sort_choice = wx.ComboBox(
            self,
            choices=["trending", "popularity", "newest"],
            style=wx.CB_READONLY,
            name="voiceLibrarySort",
        )
        self.sort_choice.SetSelection(0)
        top.Add(self.sort_choice)
        filter_box.Add(top, flag=wx.EXPAND | wx.ALL, border=4)

        mid = wx.BoxSizer(wx.HORIZONTAL)
        mid.Add(wx.StaticText(self, label="Gender:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.gender_choice = wx.ComboBox(self, choices=_GENDERS, style=wx.CB_READONLY, name="voiceLibraryGender")
        self.gender_choice.SetSelection(0)
        mid.Add(self.gender_choice, flag=wx.RIGHT, border=8)

        mid.Add(wx.StaticText(self, label="Age:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.age_choice = wx.ComboBox(self, choices=_AGES, style=wx.CB_READONLY, name="voiceLibraryAge")
        self.age_choice.SetSelection(0)
        mid.Add(self.age_choice, flag=wx.RIGHT, border=8)

        mid.Add(wx.StaticText(self, label="Accent:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.accent_ctrl = wx.TextCtrl(
            self, style=wx.TE_PROCESS_ENTER, name="voiceLibraryAccent"
        )
        self.accent_ctrl.SetToolTip("e.g. british, american, australian — press Enter to search")
        mid.Add(self.accent_ctrl, proportion=1, flag=wx.RIGHT, border=8)

        mid.Add(wx.StaticText(self, label="Language:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.language_ctrl = wx.TextCtrl(
            self, style=wx.TE_PROCESS_ENTER, name="voiceLibraryLanguage"
        )
        self.language_ctrl.SetToolTip(
            "ISO-ish language name (e.g. en, es, fr) — press Enter to search"
        )
        mid.Add(self.language_ctrl, proportion=1)

        filter_box.Add(mid, flag=wx.EXPAND | wx.ALL, border=4)

        bot = wx.BoxSizer(wx.HORIZONTAL)
        bot.Add(wx.StaticText(self, label="Use cases:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.use_cases_ctrl = wx.TextCtrl(
            self, style=wx.TE_PROCESS_ENTER, name="voiceLibraryUseCases"
        )
        self.use_cases_ctrl.SetToolTip(
            "Comma-separated: narration, gaming, advertising… — press Enter to search"
        )
        bot.Add(self.use_cases_ctrl, proportion=1, flag=wx.RIGHT, border=8)

        bot.Add(wx.StaticText(self, label="Descriptives:"), flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border=4)
        self.descriptives_ctrl = wx.TextCtrl(
            self, style=wx.TE_PROCESS_ENTER, name="voiceLibraryDescriptives"
        )
        self.descriptives_ctrl.SetToolTip(
            "Comma-separated: calm, warm, dramatic… — press Enter to search"
        )
        bot.Add(self.descriptives_ctrl, proportion=1, flag=wx.RIGHT, border=8)

        self.featured_chk = wx.CheckBox(self, label="Featured only", name="voiceLibraryFeatured")
        bot.Add(self.featured_chk, flag=wx.ALIGN_CENTER_VERTICAL)
        filter_box.Add(bot, flag=wx.EXPAND | wx.ALL, border=4)

        # Search button lives at the end of all filter fields so the user
        # fills top-to-bottom and ends on the action button. Alt+G triggers
        # it from anywhere in the filter box.
        action_bar = wx.BoxSizer(wx.HORIZONTAL)
        action_bar.AddStretchSpacer()
        self.search_btn = wx.Button(
            self, label="&Go search", name="voiceLibrarySearchBtn"
        )
        self.search_btn.SetDefault()
        self.search_btn.SetToolTip(
            "Search the voice library with the filters above (Alt+G or Enter in any field)"
        )
        self.search_btn.Bind(wx.EVT_BUTTON, self._on_search_clicked)
        action_bar.Add(self.search_btn)
        filter_box.Add(action_bar, flag=wx.EXPAND | wx.ALL, border=4)

        # Press Enter in any text field to trigger a search.
        for ctrl in (
            self.search_ctrl,
            self.accent_ctrl,
            self.language_ctrl,
            self.use_cases_ctrl,
            self.descriptives_ctrl,
        ):
            ctrl.Bind(wx.EVT_TEXT_ENTER, self._on_search_clicked)

        root.Add(filter_box, flag=wx.EXPAND | wx.ALL, border=6)

        # ---- Voice list -------------------------------------------------
        list_box = wx.StaticBoxSizer(wx.StaticBox(self, label="Voices"), wx.VERTICAL)
        # StaticText immediately before the ListBox carries the mnemonic —
        # wx forwards Alt+R focus to the next tabbable control (the list).
        list_box.Add(
            wx.StaticText(
                self, label="&Results (use arrow keys to browse):", name="voiceLibraryListLabel"
            ),
            flag=wx.LEFT | wx.TOP,
            border=4,
        )
        self.voice_list = wx.ListBox(self, style=wx.LB_SINGLE, name="voiceLibraryList")
        self.voice_list.SetToolTip("Alt+R focuses this list. Enter plays a preview.")
        self.voice_list.Bind(wx.EVT_LISTBOX, self._on_voice_selected)
        self.voice_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda _e: self._on_preview(None))
        self.voice_list.Bind(wx.EVT_KEY_DOWN, self._on_list_key)
        list_box.Add(self.voice_list, proportion=1, flag=wx.EXPAND)
        root.Add(list_box, proportion=1, flag=wx.EXPAND | wx.ALL, border=6)

        # ---- Load more (public library pagination) ----------------------
        more_row = wx.BoxSizer(wx.HORIZONTAL)
        self.load_more_btn = wx.Button(
            self, label="Load &more results", name="voiceLibraryLoadMore"
        )
        self.load_more_btn.SetToolTip(
            "Fetch the next page of public-library voices (Alt+M)"
        )
        self.load_more_btn.Bind(wx.EVT_BUTTON, self._on_load_more)
        self.load_more_btn.Disable()
        more_row.Add(self.load_more_btn)
        root.Add(more_row, flag=wx.LEFT | wx.BOTTOM, border=6)

        # ---- Details ----------------------------------------------------
        details_box = wx.StaticBoxSizer(wx.StaticBox(self, label="Voice details"), wx.VERTICAL)
        self.voice_name = wx.StaticText(self, label="Select a voice", name="voiceLibraryName")
        self.voice_desc = wx.StaticText(self, label="", name="voiceLibraryDesc")
        self.voice_meta = wx.StaticText(self, label="", name="voiceLibraryMeta")
        self.voice_desc.Wrap(800)
        details_box.Add(self.voice_name, flag=wx.LEFT | wx.TOP, border=4)
        details_box.Add(self.voice_meta, flag=wx.LEFT, border=4)
        details_box.Add(self.voice_desc, flag=wx.LEFT | wx.BOTTOM, border=4)
        root.Add(details_box, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, border=6)

        # ---- Actions ----------------------------------------------------
        action_row = wx.BoxSizer(wx.HORIZONTAL)
        self.preview_btn = wx.Button(self, label="&Preview", name="voiceLibraryPreview")
        self.preview_btn.Bind(wx.EVT_BUTTON, self._on_preview)
        self.preview_btn.Disable()
        action_row.Add(self.preview_btn, flag=wx.RIGHT, border=6)

        self.use_tts_btn = wx.Button(self, label="Use in &TTS", name="voiceLibraryUseTts")
        self.use_tts_btn.Bind(wx.EVT_BUTTON, lambda _e: self._route_voice("tts"))
        self.use_tts_btn.Disable()
        action_row.Add(self.use_tts_btn, flag=wx.RIGHT, border=6)

        self.use_dialogue_btn = wx.Button(self, label="Use in &Dialogue", name="voiceLibraryUseDialogue")
        self.use_dialogue_btn.Bind(wx.EVT_BUTTON, lambda _e: self._route_voice("dialogue"))
        self.use_dialogue_btn.Disable()
        action_row.Add(self.use_dialogue_btn, flag=wx.RIGHT, border=6)

        self.copy_id_btn = wx.Button(self, label="Copy voice ID", name="voiceLibraryCopyId")
        self.copy_id_btn.Bind(wx.EVT_BUTTON, self._on_copy_id)
        self.copy_id_btn.Disable()
        action_row.Add(self.copy_id_btn)
        root.Add(action_row, flag=wx.ALIGN_RIGHT | wx.ALL, border=6)

        self.status = wx.StaticText(self, label="", name="voiceLibraryStatus")
        root.Add(self.status, flag=wx.LEFT | wx.BOTTOM, border=6)

        self.SetSizer(root)
        self._load_user_voices()

    # ------------------------------------------------------------------
    # Source switching
    # ------------------------------------------------------------------
    def _on_source_change(self, _event: wx.Event) -> None:
        if self.mine_rb.GetValue():
            self.load_more_btn.Disable()
            self._load_user_voices()
        else:
            self._load_shared_voices()

    def _get_api_key(self) -> typing.Optional[str]:
        return storage.load_api_key()

    def _load_user_voices(self) -> None:
        api_key = self._get_api_key()
        if not api_key:
            self.status.SetLabel("API key not configured (open Settings).")
            return
        self.status.SetLabel("Loading your voices…")

        def job_func() -> typing.Any:
            return voice_lib_api.get_user_voices(api_key=api_key)

        def on_complete(job: typing.Any) -> None:
            if job.error is not None:
                wx.CallAfter(self.status.SetLabel, f"Failed: {job.error}")
                return
            wx.CallAfter(self._populate_user_voices, job.result or [])

        self.job_queue.submit(job_func, callback=on_complete)

    def _populate_user_voices(self, voices: typing.List[typing.Dict[str, typing.Any]]) -> None:
        self.user_voices = voices
        self.voice_list.Clear()
        for v in voices:
            self.voice_list.Append(v.get("name", "?"))
        self.status.SetLabel(f"{len(voices)} personal voice(s)")

    def _collect_shared_filters(self) -> typing.Dict[str, typing.Any]:
        """Read the current filter controls into get_shared_voices kwargs."""
        use_cases_raw = self.use_cases_ctrl.GetValue().strip()
        descriptives_raw = self.descriptives_ctrl.GetValue().strip()
        return {
            "search": self.search_ctrl.GetValue().strip() or None,
            "sort": self.sort_choice.GetValue(),
            "gender": self.gender_choice.GetValue(),
            "age": self.age_choice.GetValue(),
            "accent": self.accent_ctrl.GetValue().strip() or None,
            "language": self.language_ctrl.GetValue().strip() or None,
            "use_cases": [s.strip() for s in use_cases_raw.split(",") if s.strip()] or None,
            "descriptives": [s.strip() for s in descriptives_raw.split(",") if s.strip()]
            or None,
            "featured": self.featured_chk.GetValue() or None,
        }

    def _load_shared_voices(self) -> None:
        """Run a fresh public-library search from page 0 (replaces the list)."""
        self._shared_filters = self._collect_shared_filters()
        self._shared_page = 0
        self._fetch_shared(page=0, append=False)

    def _fetch_shared(self, page: int, append: bool) -> None:
        api_key = self._get_api_key()
        if not api_key:
            self.status.SetLabel("API key not configured (open Settings).")
            return
        self.status.SetLabel("Loading more…" if append else "Searching voice library…")
        self.load_more_btn.Disable()
        filters = dict(self._shared_filters)

        def job_func() -> typing.Any:
            return voice_lib_api.get_shared_voices(
                api_key=api_key, page=page, page_size=100, **filters
            )

        def on_complete(job: typing.Any) -> None:
            if job.error is not None:
                wx.CallAfter(self.status.SetLabel, f"Failed: {job.error}")
                return
            wx.CallAfter(self._populate_shared_voices, job.result or {}, append)

        self.job_queue.submit(job_func, callback=on_complete)

    def _on_load_more(self, _event: wx.Event) -> None:
        if not self.shared_rb.GetValue() or not self._shared_has_more:
            return
        self._shared_page += 1
        self._fetch_shared(page=self._shared_page, append=True)

    def _populate_shared_voices(
        self, result: typing.Mapping[str, typing.Any], append: bool = False
    ) -> None:
        batch = list(result.get("voices", []))
        if append:
            self.shared_voices.extend(batch)
        else:
            self.shared_voices = batch
            self.voice_list.Clear()
        for v in batch:
            self.voice_list.Append(v.get("name") or v.get("voice_id") or "?")

        total = result.get("total_count", len(self.shared_voices))
        self._shared_has_more = bool(result.get("has_more", False))
        self.load_more_btn.Enable(self._shared_has_more and self.shared_rb.GetValue())
        more = " — more available (Load more)" if self._shared_has_more else ""
        self.status.SetLabel(
            f"Showing {len(self.shared_voices)} of {total} voice(s){more}"
        )

    def _on_search_clicked(self, _event: wx.Event) -> None:
        if self.shared_rb.GetValue():
            self._load_shared_voices()
        else:
            # Client-side filter on user voices
            query = self.search_ctrl.GetValue().strip().lower()
            if not query:
                self._populate_user_voices(self.user_voices)
                return
            filtered = [
                v for v in self.user_voices if query in (v.get("name") or "").lower()
            ]
            self.voice_list.Clear()
            for v in filtered:
                self.voice_list.Append(v.get("name", "?"))
            self.status.SetLabel(f"Filtered to {len(filtered)} personal voice(s)")

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------
    def _current_source(self) -> typing.List[typing.Dict[str, typing.Any]]:
        return self.user_voices if self.mine_rb.GetValue() else self.shared_voices

    def _on_list_key(self, event: wx.KeyEvent) -> None:
        """Enter plays a preview. Everything else propagates normally."""
        code = event.GetKeyCode()
        if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self._on_preview(None)
            return
        event.Skip()

    def _on_voice_selected(self, _event: wx.Event) -> None:
        idx = self.voice_list.GetSelection()
        source = self._current_source()
        if idx == wx.NOT_FOUND or idx >= len(source):
            return
        voice = source[idx]
        self.selected_voice = voice
        name = voice.get("name", "?")
        vid = voice.get("voice_id", "?")

        # Shared library voices carry demographics either at the top level
        # or under a ``labels`` dict; prefer top-level but fall back to
        # ``labels`` when present. Using an explicit helper avoids the
        # operator-precedence pitfall of a chained ``or ... if ... else``.
        labels = voice.get("labels") if isinstance(voice.get("labels"), dict) else {}

        def _field(key: str) -> str:
            return str(voice.get(key) or labels.get(key) or "")

        gender = _field("gender")
        age = _field("age")
        accent = _field("accent")
        language = _field("language")
        meta_bits = [b for b in (gender, age, accent, language) if b]
        self.voice_name.SetLabel(f"{name}  ·  {vid}")
        self.voice_meta.SetLabel(" · ".join(str(b) for b in meta_bits))
        desc = voice.get("description") or ""
        self.voice_desc.SetLabel(desc[:400] + ("…" if len(desc) > 400 else ""))

        has_preview = bool(voice.get("preview_url"))
        self.preview_btn.Enable(has_preview)
        self.use_tts_btn.Enable(True)
        self.use_dialogue_btn.Enable(True)
        self.copy_id_btn.Enable(True)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _on_preview(self, _event: typing.Optional[wx.Event]) -> None:
        if not self.selected_voice:
            return
        preview_url = self.selected_voice.get("preview_url")
        if not preview_url:
            wx.MessageBox("This voice has no preview available.", "Preview", wx.OK | wx.ICON_INFORMATION)
            return

        # Stop any previous playback first so streams do not stack up
        # — stacked simpleaudio streams eventually crash the process.
        try:
            _audio_stop_all()
        except Exception:  # noqa: BLE001
            pass

        cached = self._preview_cache.get(preview_url)
        if cached and os.path.exists(cached):
            try:
                play_file(cached)
                return
            except Exception as exc:  # noqa: BLE001
                wx.MessageBox(f"Failed to play cached preview: {exc}", "Error", wx.OK | wx.ICON_ERROR)
                return

        self.status.SetLabel("Downloading preview…")

        def job_func() -> typing.Any:
            data = voice_lib_api.fetch_preview_bytes(preview_url)
            fd, path = tempfile.mkstemp(suffix=".mp3", prefix="voice_preview_")
            os.close(fd)
            with open(path, "wb") as fh:
                fh.write(data)
            return path

        def on_complete(job: typing.Any) -> None:
            if job.error is not None:
                wx.CallAfter(self.status.SetLabel, f"Preview failed: {job.error}")
                return
            path = job.result
            self._preview_cache[preview_url] = path
            wx.CallAfter(self._play_preview, path)

        self.job_queue.submit(job_func, callback=on_complete)

    def _play_preview(self, path: str) -> None:
        try:
            play_file(path)
            self.status.SetLabel("Playing preview.")
        except Exception as exc:  # noqa: BLE001
            wx.MessageBox(f"Failed to play preview: {exc}", "Error", wx.OK | wx.ICON_ERROR)

    def _route_voice(self, target: str) -> None:
        if not self.selected_voice:
            return
        voice_id = self.selected_voice.get("voice_id")
        voice_name = self.selected_voice.get("name", "")
        if not voice_id:
            return
        frame = wx.GetTopLevelParent(self)
        router = getattr(frame, "use_voice", None)
        if callable(router):
            router(target, voice_id, voice_name)
            self.status.SetLabel(f"Sent '{voice_name}' to {target}")
        else:
            # Fallback: copy to clipboard.
            if wx.TheClipboard.Open():
                wx.TheClipboard.SetData(wx.TextDataObject(voice_id))
                wx.TheClipboard.Close()
            self.status.SetLabel(f"Clipboard: {voice_id}")

    def _on_copy_id(self, _event: wx.Event) -> None:
        if not self.selected_voice:
            return
        voice_id = self.selected_voice.get("voice_id", "")
        if voice_id and wx.TheClipboard.Open():
            wx.TheClipboard.SetData(wx.TextDataObject(voice_id))
            wx.TheClipboard.Close()
            self.status.SetLabel(f"Copied: {voice_id}")
