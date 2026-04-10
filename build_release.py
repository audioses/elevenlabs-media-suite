"""Build a self-contained release of ElevenLabs Desktop.

Run with:

    python build_release.py

This wraps PyInstaller so we don't need to hand-maintain a .spec file.
It produces ``dist/ElevenLabsDesktop/`` with an ``ElevenLabsDesktop.exe``
entry point on Windows (or the platform-appropriate binary elsewhere).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(ROOT, "src", "ui", "main.py")
APP_NAME = "ElevenLabsDesktop"


def main() -> int:
    if not os.path.exists(ENTRY):
        print(f"entry point not found: {ENTRY}")
        return 1

    # PyInstaller must be installed in the current interpreter.
    try:
        import PyInstaller  # noqa: F401
    except Exception:
        print("PyInstaller is not installed. Run: pip install pyinstaller")
        return 1

    dist_dir = os.path.join(ROOT, "dist")
    build_dir = os.path.join(ROOT, "build")

    for path in (dist_dir, build_dir):
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        APP_NAME,
        "--paths",
        os.path.join(ROOT, "src"),
        "--collect-submodules",
        "elevenlabs",
        "--hidden-import",
        "pydub",
        "--hidden-import",
        "simpleaudio",
        ENTRY,
    ]

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        return result.returncode

    # Copy README into release folder for discoverability.
    readme = os.path.join(ROOT, "README.md")
    target_dir = os.path.join(dist_dir, APP_NAME)
    if os.path.exists(readme) and os.path.isdir(target_dir):
        try:
            shutil.copy2(readme, target_dir)
        except Exception as exc:  # noqa: BLE001
            print(f"warning: could not copy README: {exc}")

    print(f"\nRelease written to: {target_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
