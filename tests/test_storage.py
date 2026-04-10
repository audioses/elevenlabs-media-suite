import importlib
import types

import pytest

# Import the storage module (will use monkeypatch to replace keyring functions)
storage = importlib.import_module("config.storage")


class DummyKeyring:
    def __init__(self):
        self._store = {}

    def set_password(self, service, name, value):
        self._store[(service, name)] = value

    def get_password(self, service, name):
        return self._store.get((service, name))

    def delete_password(self, service, name):
        if (service, name) in self._store:
            del self._store[(service, name)]
        else:
            raise Exception("password not found")


@pytest.fixture
def dummy_keyring(monkeypatch):
    d = DummyKeyring()
    kr_mod = types.SimpleNamespace(
        set_password=d.set_password,
        get_password=d.get_password,
        delete_password=d.delete_password,
    )
    monkeypatch.setitem(importlib.sys.modules, "keyring", kr_mod)
    # re-import storage to pick up monkeypatched keyring module
    importlib.reload(storage)
    return d


def test_save_and_load_api_key(dummy_keyring):
    storage.save_api_key("my-secret")
    assert storage.load_api_key() == "my-secret"


def test_clear_api_key(dummy_keyring):
    storage.save_api_key("abc")
    assert storage.load_api_key() == "abc"
    storage.clear_api_key()
    assert storage.load_api_key() is None