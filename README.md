# ElevenLabs Media Suite

An accessible, keyboard-first wxPython desktop app that puts the entire
[ElevenLabs](https://elevenlabs.io) API in a single window — text-to-speech,
dialogue, sound effects, music, voice cloning and design, dubbing,
transcription and more.

**Version 1.2.0 · [Changelog](CHANGELOG.md) · [MIT licensed](LICENSE)**

## Why this exists

The ElevenLabs web console is great — until you're churning out fifty takes,
juggling voices across a dozen different features, or driving the whole thing
from the keyboard with a screen reader. This wraps the same SDK in a native
desktop client built for **sound designers, voice-over artists, and music
editors** who'd rather work at the speed of a local app:

- **Every feature is one combobox away.** No tab-strip maze — a single
  feature selector swaps the panel in place.
- **Every output names itself.** Generations are saved as
  `fire_ambient-001-a1b2c3.mp3` with a JSON sidecar recording the prompt,
  model, settings, and (for music) the full composition plan — so you can
  still find that one take six months from now.
- **Nothing blocks.** Long renders run on a background job queue; the UI and
  your screen reader stay responsive.
- **Accessibility is the design, not a bolt-on.** Labelled controls,
  accelerator keys, and a predictable focus order throughout.
- **Your key stays yours.** The API key lives in the OS keyring, never on
  disk in plain text.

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
tests/              - pytest modules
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

The full suite should pass. Unit tests cover:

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

[MIT](LICENSE) © ElevenLabs Media Suite contributors. Do what you like;
just keep the notice.

> Not affiliated with or endorsed by ElevenLabs. "ElevenLabs" is a
> trademark of its respective owner; this is an independent client.
