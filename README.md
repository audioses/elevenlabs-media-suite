# ElevenLabs Media Suite

A native wxPython desktop client for the [ElevenLabs](https://elevenlabs.io)
API aimed at **sound designers, voice-over creators, and music editors**.
Every major SDK surface is exposed through an accessible, keyboard-first UI,
and your API key is stored in the OS keyring.

**Current version:** `1.1.0` — "Media Suite" release.

## What's new in 1.1

- **Latest models by default** — `eleven_v3` for TTS & Dialogue, `music_v1`
  for Music, `scribe_v2` for STT, `eleven_text_to_sound_v2` for SFX. Every
  selector exposes a "Latest (recommended)" option that tracks upstream
  changes automatically.
- **Fixed subscription crash** — the Settings dialog no longer errors with
  `'UserClient' object has no attribute 'get_subscription'` on SDK 2.x. A
  compatibility shim bridges the 1.x and 2.x API shapes transparently.
- **Multi-speaker Text-to-Dialogue rebuilt from scratch** — each line gets
  its own voice picker and text box, and the request is sent as
  `text_to_dialogue.convert(inputs=[DialogueInput, ...])` (the correct 2.x
  signature — the previous implementation silently fell back to plain TTS).
- **Meaningful asset filenames** — generated sound effects, music, voices
  and dialogues are now saved as e.g. `fire_ambient-001-a1b2c3.mp3`. Each
  file comes with a JSON sidecar recording prompt, model, voice settings,
  duration, and (for music) the full composition plan.
- **Music composition plan editor** — the `sdk.music.composition_plan`
  output is finally used: create a plan from a prompt, edit sections (name,
  duration, styles, lyrics) and positive/negative global styles, save/load
  plans as JSON, and **remix from an existing plan**. Instrumental toggle
  and respect-section-durations flag are both exposed.
- **Voice discovery** — the Voice Library tab grows filters for gender,
  age, accent, language, use cases and descriptives. Previews download and
  play inline (SSRF-guarded to the ElevenLabs CDN), and one-click buttons
  route a selected voice to the TTS or Dialogue tab.
- **SFX enhancements** — seamless-loop flag, output format picker, and
  multi-take generation (1–10 takes per click) with numbered filenames.
- **Unified navigation** — the feature selector combobox is the single
  source of truth. The old `wx.Notebook` tab strip (which showed BOTH a
  combobox AND tabs at once) has been replaced with a tab-less
  `wx.Simplebook` so there's only one way to switch features — fixing the
  "UI is flaky" perception.
- **Tests work again** — the previously broken test suite now collects and
  runs (51 legacy tests + 13 new ones = 64/64 green).

## Features

| Area                       | Tab name                   |
| -------------------------- | -------------------------- |
| Text to Speech             | Text to Speech             |
| Text to Dialogue (v3)      | Text to Dialogue (v3)      |
| Sound Effects              | Sound Effects              |
| Music (w/ composition plan)| Music                      |
| Voice Discovery + routing  | Voice Discovery            |
| Voice Design               | Voice Design               |
| Voice Cloning (IVC)        | Voice Cloning              |
| Voice Changer (STS)        | Voice Changer              |
| Voice Isolation            | Voice Isolation            |
| Speech to Text             | Speech to Text             |
| Dubbing                    | Dubbing                    |
| Forced Alignment           | Forced Alignment           |
| Pronunciation dictionaries | Pronunciation Dictionaries |
| Generation history         | History                    |
| Account / subscription     | Settings dialog            |

## Accessibility

Designed with screen-reader use in mind:

- Every input is paired with a `StaticText` label that carries its
  accelerator (e.g. `&Feature` → `Alt+F`).
- The feature combobox is the ONLY way to switch features. The content
  panel swaps in place via `wx.Simplebook` — there is no tab strip to
  confuse users or focus order.
- Focus never jumps into a swapped-in panel automatically; you stay on
  the combobox and `Tab` into the panel intentionally.
- Long-running work runs on the `JobQueue`, so the UI and screen reader
  stay responsive.

## Quick start (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src/ui/main.py
```

On first launch press `Alt+S` (or click **Settings**), paste your
`xi-api-key`, and click **Save**. The key is stored in the OS keyring
via `keyring`. The Settings dialog also shows your subscription tier and
character usage.

## Keyboard shortcuts

| Shortcut    | Action                      |
| ----------- | --------------------------- |
| `Alt+S`     | Open Settings               |
| `Alt+F`     | Focus the feature combobox  |
| `Ctrl+Q`    | Quit                        |
| `Alt+<key>` | Activate labelled controls  |

## Asset naming convention

Generated files live under:

```
sounds/   - Text-to-Sound-Effects output
music/    - Music generation output (+ composition plan JSON)
voices/   - Text-to-Speech voice-over output
dialogue/ - Multi-speaker dialogue output
```

Each file follows the pattern `{slug}-{counter}-{shortid}.{ext}`:

- **slug**: first two or three alphanumeric words of the prompt,
  lowercased, underscore-joined (e.g. `thunder_drum_roll`)
- **counter**: 3-digit per-slug counter; increments each time you reuse
  the same prompt
- **shortid**: 6 hex chars from `uuid.uuid4` to prevent collisions across
  parallel generations or multiple app instances

Alongside each audio file is a `.json` sidecar with:

```json
{
  "kind": "sfx",
  "prompt": "thunder drum roll, close mic",
  "model": "eleven_text_to_sound_v2",
  "duration_seconds": 3.5,
  "prompt_influence": 0.9,
  "loop": false,
  "output_format": "mp3_44100_128",
  "take": 1,
  "of": 3
}
```

## Sound playback

Playback runs on a background thread and tries three backends in order:

1. `simpleaudio` (+ `pydub` decoding) — precise, controllable
2. `winsound` for `.wav` on Windows — zero-dep, rock-solid
3. The OS default player via `os.startfile` / `open` / `xdg-open`

Non-ASCII paths (e.g. `C:\Users\ömer\...`) are handled correctly on
Windows. A crash in any backend is logged and transparently falls
through to the next one — it can never bring down the UI.

## Layout

Canonical `src/` layout with tests, docs, and packaging config at the
repo root:

```
src/
  api/              - ElevenLabs SDK wrappers, one module per feature
                      sdk_client.py holds the 1.x/2.x compatibility shim
  config/           - Keyring storage, logger, asset naming utility
  ui/               - wxPython app, main window, tabs
    tabs/           - One panel class per feature
  workers/          - Background JobQueue
tests/              - pytest modules (64 tests)
docs/               - Historical design notes (plan.md, etc.)
.github/
  workflows/
    ci.yml          - Runs tests on every push / PR
    release.yml     - Tag-triggered PyInstaller Windows release
  ISSUE_TEMPLATE/   - Bug report + feature request forms
conftest.py         - Puts src/ on sys.path for pytest collection
pyproject.toml      - Project metadata, pytest + ruff + coverage config
requirements.txt    - Runtime dependency pins
build_release.py    - PyInstaller build entry
CHANGELOG.md
CONTRIBUTING.md
LICENSE             - MIT
README.md
```

## Building a release

```powershell
python build_release.py
```

This produces a self-contained `dist/ElevenLabsDesktop/` folder plus an
`ElevenLabsDesktop.exe` entry point. The script also copies the
`README.md` into the release folder.

## Testing

```powershell
pytest
pytest --cov=src --cov-report=term-missing
```

All 64 tests should pass. New unit tests cover:

- Asset naming helper (slugify, counter increment, category guard, sidecar)
- User/subscription compatibility shim (both 1.x and 2.x SDK shapes)
- Text-to-Dialogue uses the multi-speaker `inputs` API
- Model resolver maps "latest (recommended)" to the newest ID per feature
- Voice preview URL SSRF guard (https only, allowlisted hosts, size cap)
- Music composition plan loader (rejects non-dict and oversized files)

## Security notes

- The API key is stored in the OS keyring, never logged in plain text.
- Voice preview downloads are restricted to ElevenLabs-owned hostnames,
  HTTPS-only, with redirects disabled and a 5 MB cap.
- The asset naming helper refuses any category outside `sounds`, `music`,
  `voices`, `dialogue` to prevent a future caller from writing outside
  the asset root.
- Composition plan JSON loads are size-capped (1 MB) and must be a
  JSON object at the top level.

## Logs

Log files are written to:

- Windows: `%LOCALAPPDATA%\ElevenLabsDesktop\logs\app.log`
- macOS:   `~/Library/Logs/ElevenLabsDesktop/app.log`
- Linux:   `~/.local/share/ElevenLabsDesktop/logs/app.log`

Logs are mirrored into the in-app **Activity log** pane at the bottom of
the main window.

## License

Prototype for demonstration purposes. No license attached.
