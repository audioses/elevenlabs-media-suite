"""Guards around voice preview URL fetching (SSRF protection)."""

from __future__ import annotations

import pytest

from api import voice_library


def test_rejects_non_https_scheme():
    with pytest.raises(ValueError, match="non-HTTPS"):
        voice_library.fetch_preview_bytes("http://api.elevenlabs.io/preview.mp3")


def test_rejects_file_url():
    with pytest.raises(ValueError):
        voice_library.fetch_preview_bytes("file:///etc/passwd")


def test_rejects_untrusted_host():
    with pytest.raises(ValueError, match="untrusted host"):
        voice_library.fetch_preview_bytes("https://attacker.example.com/a.mp3")


def test_rejects_metadata_endpoint():
    with pytest.raises(ValueError):
        voice_library.fetch_preview_bytes("https://169.254.169.254/latest/meta-data")


def test_rejects_empty_url():
    with pytest.raises(ValueError, match="empty"):
        voice_library.fetch_preview_bytes("")


def test_accepts_elevenlabs_host(monkeypatch):
    class _FakeResp:
        status_code = 200

        def iter_content(self, chunk_size):
            yield b"OK"

        def close(self):
            pass

    def _fake_get(url, timeout, allow_redirects, stream):
        assert allow_redirects is False
        return _FakeResp()

    monkeypatch.setattr(voice_library.requests, "get", _fake_get)
    data = voice_library.fetch_preview_bytes("https://storage.googleapis.com/elevenlabs/preview.mp3")
    assert data == b"OK"


def test_cap_rejects_oversized_body(monkeypatch):
    class _FakeResp:
        status_code = 200

        def iter_content(self, chunk_size):
            # 6 MB — exceeds 5 MB cap.
            yield b"a" * (6 * 1024 * 1024)

        def close(self):
            pass

    monkeypatch.setattr(voice_library.requests, "get", lambda *a, **k: _FakeResp())
    with pytest.raises(RuntimeError, match="maximum"):
        voice_library.fetch_preview_bytes("https://api.elevenlabs.io/preview.mp3")
