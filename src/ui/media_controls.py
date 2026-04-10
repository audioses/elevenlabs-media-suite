import wx
import typing

"""
Reusable media controls panel used by TTS, Music and SFX tabs.

Usage:
    controls = MediaControls(parent,
                             on_generate=panel.on_generate,
                             on_play=panel.on_play,
                             on_play_sfx=panel.on_play_sfx,
                             on_play_music=panel.on_play_music,
                             on_stop_music=panel.on_stop_music,
                             on_save=panel.on_save,
                             show_play_sfx=True,
                             show_play_music=False)

Buttons are exposed as attributes for backwards compatibility:
    controls.generate_btn, controls.play_btn, controls.play_sfx_btn,
    controls.play_music_btn, controls.stop_music_btn, controls.save_btn
"""

class MediaControls(wx.Panel):
    def __init__(self, parent,
                 on_generate: typing.Optional[typing.Callable] = None,
                 on_play: typing.Optional[typing.Callable] = None,
                 on_play_sfx: typing.Optional[typing.Callable] = None,
                 on_play_music: typing.Optional[typing.Callable] = None,
                 on_stop_music: typing.Optional[typing.Callable] = None,
                 on_save: typing.Optional[typing.Callable] = None,
                 show_generate: bool = True,
                 show_play: bool = True,
                 show_play_sfx: bool = True,
                 show_play_music: bool = False,
                 show_save: bool = True):
        super().__init__(parent)
        self._callbacks = {
            "generate": on_generate,
            "play": on_play,
            "play_sfx": on_play_sfx,
            "play_music": on_play_music,
            "stop_music": on_stop_music,
            "save": on_save,
        }

        sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Generate button
        self.generate_btn = None
        if show_generate:
            self.generate_btn = wx.Button(self, label="Generate")
            if on_generate:
                self.generate_btn.Bind(wx.EVT_BUTTON, on_generate)
            sizer.Add(self.generate_btn)

        # Play (general) button
        self.play_btn = None
        if show_play:
            self.play_btn = wx.Button(self, label="Play")
            if on_play:
                self.play_btn.Bind(wx.EVT_BUTTON, on_play)
            self.play_btn.Disable()
            sizer.Add(self.play_btn, flag=wx.LEFT, border=6)

        # Play SFX (short, non-blocking)
        self.play_sfx_btn = None
        if show_play_sfx:
            self.play_sfx_btn = wx.Button(self, label="Play SFX")
            if on_play_sfx:
                self.play_sfx_btn.Bind(wx.EVT_BUTTON, on_play_sfx)
            self.play_sfx_btn.Disable()
            sizer.Add(self.play_sfx_btn, flag=wx.LEFT, border=6)

        # Play background music (looping)
        self.play_music_btn = None
        if show_play_music:
            self.play_music_btn = wx.Button(self, label="Play Music")
            if on_play_music:
                self.play_music_btn.Bind(wx.EVT_BUTTON, on_play_music)
            self.play_music_btn.Disable()
            sizer.Add(self.play_music_btn, flag=wx.LEFT, border=6)

            self.stop_music_btn = wx.Button(self, label="Stop Music")
            if on_stop_music:
                self.stop_music_btn.Bind(wx.EVT_BUTTON, on_stop_music)
            self.stop_music_btn.Disable()
            sizer.Add(self.stop_music_btn, flag=wx.LEFT, border=6)
        else:
            # ensure attributes exist for callers
            self.play_music_btn = None
            self.stop_music_btn = None

        # Save button
        self.save_btn = None
        if show_save:
            self.save_btn = wx.Button(self, label="Save...")
            if on_save:
                self.save_btn.Bind(wx.EVT_BUTTON, on_save)
            self.save_btn.Disable()
            sizer.Add(self.save_btn, flag=wx.LEFT, border=6)

        self.SetSizer(sizer)

    # Convenience helpers
    def enable_playback_controls(self):
        if self.play_btn:
            self.play_btn.Enable()
        if self.play_sfx_btn:
            self.play_sfx_btn.Enable()
        if self.play_music_btn:
            self.play_music_btn.Enable()
        if self.save_btn:
            self.save_btn.Enable()

    def disable_all(self):
        for attr in ("generate_btn", "play_btn", "play_sfx_btn", "play_music_btn", "stop_music_btn", "save_btn"):
            btn = getattr(self, attr, None)
            if btn:
                try:
                    btn.Disable()
                except Exception:
                    pass

    def enable_all(self):
        for attr in ("generate_btn", "play_btn", "play_sfx_btn", "play_music_btn", "stop_music_btn", "save_btn"):
            btn = getattr(self, attr, None)
            if btn:
                try:
                    btn.Enable()
                except Exception:
                    pass