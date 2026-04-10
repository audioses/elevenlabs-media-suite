# Contributing

Thanks for your interest in contributing! This project is a native
wxPython desktop client for ElevenLabs, aimed at sound designers,
voice-over creators, and music editors. Accessibility (screen-reader
friendly, keyboard-first) is a core requirement — please keep it in
mind when proposing UI changes.

## Getting set up

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install pytest pytest-cov ruff

# Run the app:
python src/ui/main.py

# Run the tests:
pytest
```

Project layout (canonical `src/` layout):

```
src/
  api/        - ElevenLabs SDK wrappers, one module per feature
  config/     - Keyring storage, logger, asset naming helper
  ui/         - wxPython app, main window, tabs
  workers/    - Background job queue
tests/        - pytest test modules
docs/         - Historical design docs (e.g. plan.md)
conftest.py   - Adds src/ to sys.path for test collection
pyproject.toml
```

## Opening a pull request

1. **Fork and branch.** Use short, descriptive branch names:
   `fix-subscription-crash`, `feat-music-stems`, `docs-readme-polish`.
2. **Write tests first.** All new logic needs a unit test under
   `tests/`. The current suite is 64 tests and must stay green.
3. **Run the full check locally:**
   ```powershell
   ruff check src tests
   pytest
   ```
4. **Update `CHANGELOG.md`** under the `[Unreleased]` section (create
   it if it doesn't exist).
5. **Keep PRs small.** One feature or fix per PR. Mechanical refactors
   (rename, reformat) should be separate from behaviour changes.

## Coding style

- Python 3.10+; prefer type hints for new public functions.
- Follow [PEP 8](https://peps.python.org/pep-0008/) — `ruff` enforces it.
- wxPython controls: every `TextCtrl`, `ComboBox`, `Button`, etc. needs
  an accessible label (a paired `StaticText` with an accelerator
  character like `&Voice`) and a `name=` kwarg so screen readers can
  identify it.
- Never block the UI thread. Use `job_queue.submit(...)` for any
  network or file I/O, and marshal UI updates back with `wx.CallAfter`.
- Never log the API key. Never print secrets on error paths.

## Accessibility checklist

When touching the UI:

- [ ] Every input has a visible label with an accelerator
- [ ] Focus order is sane — new controls are reachable via Tab only
- [ ] Long operations run on the `JobQueue` and update a status label
- [ ] No control auto-steals focus (especially after tab swaps)
- [ ] Error messages use `wx.MessageBox` with an icon, not silent logs

## Releasing (maintainers)

1. Bump the version in `pyproject.toml` **and** `src/ui/main.py`
   (`APP_VERSION`).
2. Move the `[Unreleased]` section in `CHANGELOG.md` under a new
   `[x.y.z] — YYYY-MM-DD` heading.
3. Commit: `chore: release v1.2.0`.
4. Tag and push:
   ```powershell
   git tag v1.2.0
   git push origin main --tags
   ```
5. GitHub Actions builds the Windows bundle, creates the Release, and
   uploads the zip. Check `Actions → Release` for progress.

## Security reports

Please do **not** file public issues for security bugs. Email the
maintainer or use GitHub's "Report a vulnerability" link on the
repository's Security tab instead. In particular, we care about:

- API key leakage on error paths or in logs
- SSRF (the preview URL fetcher is currently allowlist-guarded)
- Path traversal in the asset naming helper
- Unsafe deserialization of composition plans

## License

By contributing, you agree that your contributions will be licensed
under the [MIT License](LICENSE).
