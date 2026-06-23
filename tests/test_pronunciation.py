"""Pronunciation dictionaries migration.

SDK 2.x renamed ``pronunciation_dictionary`` -> ``pronunciation_dictionaries``
and ``add_from_rules`` / ``add_from_file`` -> ``create_from_*``.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from api import pronunciation


@pytest.fixture
def mock_client():
    client = MagicMock()
    client.api_key = "k"
    return client


@pytest.fixture
def mock_sdk():
    # Patch only get_instance so the real SDKWrapper.call_first shim (used by
    # pronunciation.py to tolerate the get_all/add_from_* renames) still runs.
    sdk = MagicMock()
    instance = MagicMock()
    instance.sdk = sdk
    with patch("api.pronunciation.SDKWrapper.get_instance", return_value=instance):
        yield sdk


def test_list_dictionaries_uses_plural_client_and_list(mock_sdk, mock_client):
    pd = mock_sdk.pronunciation_dictionaries
    pd.list.return_value = SimpleNamespace(
        pronunciation_dictionaries=[{"id": "d1", "name": "Brand terms"}]
    )
    out = pronunciation.list_dictionaries(mock_client)
    assert out == [{"id": "d1", "name": "Brand terms"}]
    pd.list.assert_called_once()


def test_create_from_rules_uses_new_name(mock_sdk, mock_client):
    pd = mock_sdk.pronunciation_dictionaries
    pd.create_from_rules.return_value = SimpleNamespace(id="d2")
    rules = [{"string_to_replace": "tomato", "alias": "toe-may-toe"}]
    out = pronunciation.create_from_rules(mock_client, "Aliases", rules)
    assert out == {"id": "d2", "name": "Aliases"}
    kwargs = pd.create_from_rules.call_args.kwargs
    assert kwargs["name"] == "Aliases"
    assert kwargs["rules"] == rules


def test_create_from_rules_validates_input(mock_sdk, mock_client):
    with pytest.raises(ValueError, match="at least one rule"):
        pronunciation.create_from_rules(mock_client, "Aliases", [])


def test_create_from_file_uses_new_name(mock_sdk, mock_client, tmp_path):
    pls = tmp_path / "dict.pls"
    pls.write_text("<lexicon/>")
    pd = mock_sdk.pronunciation_dictionaries
    pd.create_from_file.return_value = SimpleNamespace(id="d3")
    out = pronunciation.create_from_file(mock_client, "FromFile", str(pls))
    assert out == {"id": "d3", "name": "FromFile"}
    pd.create_from_file.assert_called_once()
