# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.0] — 2026-07-09

### Added
- **ElevenLabs SDK 2.53** — migrated from 2.34; wraps the new
  `music_v2` model and seed support. SDK floor bumped to
  `elevenlabs>=2.53.0,<3`.

### Fixed
- **Voice Changer (speech-to-speech)** — `voice_settings` is now sent as
  a JSON-encoded string (the SDK's multipart contract) instead of a
  `VoiceSettings` object, which the API silently ignored.
- **Public voice-library search** — results are now paginated instead of
  capped at the first 30.

## [1.1.0] — 2026-04-10

### Added
- **Meaningful asset filenames** — generated SFX, music, voices and
  dialogues are saved as `{slug}-{counter}-{shortid}.{ext}` (e.g.
  `fire_ambient-001-a1b2c3.mp3`). Each file is accompanied by a `.json`
  sidecar with the full generation context (prompt, model, voice
  settings, duration, composition plan).
- **Multi-speaker Text-to-Dialogue** — rebuilt on the SDK 2.x
  `text_to_dialogue.convert(inputs=[DialogueInput, ...])` API. The tab
  exposes a scrollable list of speaker lines with per-line voice
  pickers; previously the tab silently fell back to plain TTS.
- **Music composition plan editor** — UI for `positive_global_styles`,
  `negative_global_styles`, and `sections[]`. Load / save / remix plans
  as JSON. Instrumental toggle and respect-section-durations flag.
- **Voice discovery** — Voice Library tab grows filters for gender,
  age, accent, language, use cases, descriptives, and featured-only.
  Inline preview playback (SSRF-guarded) and one-click "Use in TTS" /
  "Use in Dialogue" routing.
- **SFX enhancements** — seamless-loop flag, output-format picker
  (mp3/wav/pcm), multi-take generation (1–10 takes per click with
  numbered filenames), recent-takes list with double-click playback.
- **Latest-model constants** (`src/api/models.py`) — single source of
  truth for recommended model IDs per feature; every selector exposes
  "latest (recommended)" that resolves to `eleven_v3`, `music_v1`,
  `scribe_v2`, etc.
- **Compatibility shim** (`src/api/sdk_client.py`) — bridges SDK 1.x
  and 2.x naming differences (`get_all` → `list`, `user.get_subscription`
  → `user.subscription.get`).
- **64 unit tests**, up from 0 green (the previous suite was 100%
  broken by import errors). New tests: naming helper, user/subscription
  shim, dialogue inputs contract, model resolver, voice preview URL
  SSRF guard, music plan loader guard.
- **GitHub Actions** — CI workflow runs tests on every push/PR;
  release workflow builds a Windows PyInstaller bundle on tag push.
- **MIT license**, `pyproject.toml`, `CHANGELOG.md`, `CONTRIBUTING.md`,
  issue templates, and `docs/` folder for historical design notes.

### Fixed
- **Settings dialog crash** — `'UserClient' object has no attribute
  'get_subscription'` no longer appears on SDK 2.x.
- **`history.list` / `models.list` AttributeError** — routed through
  the compatibility shim.
- **UI flakiness** — replaced `wx.Notebook` (which showed a tab strip
  AND a combobox, two ways to switch features) with a tab-less
  `wx.Simplebook`. The combobox is now the only navigation control.
- **Test suite** — added `conftest.py` and reorganised `src/tests/` →
  top-level `tests/` so pytest collects correctly.

### Changed
- App title: "ElevenLabs Desktop" → "ElevenLabs Media Suite".
- Version: `1.0.0` → `1.1.0`.
- Default TTS/dialogue/music/STT/SFX/SFS models upgraded to the
  current ElevenLabs recommended IDs.
- `requirements.txt` SDK floor bumped to `elevenlabs>=2.34.0,<3`.
- Project layout moved to the canonical `src/` layout with top-level
  `tests/` and `docs/`.

### Security
- Voice preview downloads restricted to HTTPS + allowlisted ElevenLabs
  hostnames, redirects disabled, 5 MB cap.
- Composition plan JSON loads are size-capped (1 MB) and must have a
  JSON object at the top level.
- `next_asset_path` refuses any category outside
  `{sounds, music, voices, dialogue}` to prevent future path traversal.

## [1.0.0] — Earlier prototype

- Initial wxPython client covering TTS, STT, dubbing, voice design,
  voice cloning, voice isolation, forced alignment, pronunciation
  dictionaries, history, and basic SFX/music generation.
