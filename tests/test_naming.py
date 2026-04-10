"""Tests for the asset naming helper."""

from __future__ import annotations

import json
import os

import pytest

from config import naming


class TestSlugify:
    def test_empty_prompt_returns_untitled(self):
        assert naming.slugify("") == "untitled"
        assert naming.slugify("   ") == "untitled"
        assert naming.slugify("!@#$") == "untitled"

    def test_strips_punctuation_and_lowercases(self):
        assert naming.slugify("Hello, World!") == "hello_world"

    def test_handles_unicode_accents(self):
        assert naming.slugify("Café Mystérieux") == "cafe_mysterieux"

    def test_limits_word_count(self):
        slug = naming.slugify("a thunderous drum roll in a cave", max_words=3)
        assert slug == "a_thunderous_drum"

    def test_default_uses_three_words(self):
        slug = naming.slugify("fire crackling softly in fireplace")
        assert slug == "fire_crackling_softly"

    def test_respects_48_char_limit(self):
        long = "word " * 20
        slug = naming.slugify(long, max_words=20)
        assert len(slug) <= 48


class TestBuildFilename:
    def test_shape(self):
        name = naming.build_filename("fire_ambient", 7, ".mp3")
        # fire_ambient-007-XXXXXX.mp3
        prefix, rest = name.split("-", 1)
        assert prefix == "fire_ambient"
        counter, tail = rest.split("-", 1)
        assert counter == "007"
        shortid, ext = tail.split(".")
        assert len(shortid) == 6
        assert ext == "mp3"

    def test_adds_leading_dot(self):
        name = naming.build_filename("x", 1, "wav")
        assert name.endswith(".wav")


class TestCategoryGuard:
    def test_rejects_unknown_category(self):
        with pytest.raises(ValueError):
            naming.next_asset_path("../etc", "anything", ".mp3")

    def test_rejects_path_traversal_category(self):
        with pytest.raises(ValueError):
            naming.next_asset_path("sounds/../../evil", "x", ".mp3")

    def test_allows_known_categories(self, tmp_path, monkeypatch):
        from config import storage

        def _fake_ensure(category: str) -> str:
            path = os.path.join(tmp_path, category)
            os.makedirs(path, exist_ok=True)
            return path

        monkeypatch.setattr(storage, "ensure_asset_dir", _fake_ensure)
        for cat in ("sounds", "music", "voices", "dialogue"):
            audio, _ = naming.next_asset_path(cat, "demo prompt", ".mp3", meta={})
            assert cat in audio


class TestNextAssetPath:
    def test_increments_counter_for_same_slug(self, tmp_path, monkeypatch):
        # Redirect the storage root to tmp_path.
        from config import storage

        def _fake_ensure(category: str) -> str:
            path = os.path.join(tmp_path, category)
            os.makedirs(path, exist_ok=True)
            return path

        monkeypatch.setattr(storage, "ensure_asset_dir", _fake_ensure)

        # Create three files for the same prompt.
        p1, _ = naming.next_asset_path("sounds", "thunder drum roll", ".mp3", meta={"k": 1})
        open(p1, "wb").close()
        p2, _ = naming.next_asset_path("sounds", "thunder drum roll", ".mp3", meta={"k": 2})
        open(p2, "wb").close()
        p3, _ = naming.next_asset_path("sounds", "thunder drum roll", ".mp3", meta={"k": 3})
        open(p3, "wb").close()

        counters = []
        for p in (p1, p2, p3):
            rest = os.path.basename(p).split("-", 1)[1]
            counters.append(int(rest.split("-", 1)[0]))
        assert counters == [1, 2, 3]

    def test_writes_sidecar_json(self, tmp_path, monkeypatch):
        from config import storage

        def _fake_ensure(category: str) -> str:
            path = os.path.join(tmp_path, category)
            os.makedirs(path, exist_ok=True)
            return path

        monkeypatch.setattr(storage, "ensure_asset_dir", _fake_ensure)

        _, meta_path = naming.next_asset_path(
            "music", "calm piano night", ".mp3", meta={"model": "music_v1"}
        )
        assert os.path.exists(meta_path)
        with open(meta_path) as fh:
            data = json.load(fh)
        assert data == {"model": "music_v1"}

    def test_different_slugs_use_independent_counters(self, tmp_path, monkeypatch):
        from config import storage

        def _fake_ensure(category: str) -> str:
            path = os.path.join(tmp_path, category)
            os.makedirs(path, exist_ok=True)
            return path

        monkeypatch.setattr(storage, "ensure_asset_dir", _fake_ensure)

        p_a, _ = naming.next_asset_path("sounds", "rain on roof", ".mp3", meta={})
        open(p_a, "wb").close()
        p_b, _ = naming.next_asset_path("sounds", "laser blast noise", ".mp3", meta={})
        open(p_b, "wb").close()

        # filename shape: {slug}-{NNN}-{shortid}.{ext}
        # slug itself may contain underscores, so we split on "-".
        def _counter(path: str) -> int:
            parts = os.path.basename(path).split("-")
            # parts: [slug, "NNN", "shortid.ext"]
            return int(parts[1])

        assert _counter(p_a) == 1
        assert _counter(p_b) == 1
