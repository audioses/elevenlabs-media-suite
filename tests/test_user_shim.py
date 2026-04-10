"""Tests for the subscription/user compatibility shim."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from api import sdk_client, user


class _FakeSub:
    def __init__(self, data):
        self._data = data

    def get(self):
        return self._data


class _FakeUserModern:
    """SDK 2.x shape: ``user.subscription.get()``."""

    def __init__(self):
        self.subscription = _FakeSub({"tier": "creator", "character_count": 1234})

    def get(self):
        return {"email": "tester@example.com"}


class _FakeUserLegacy:
    """SDK 1.x shape: ``user.get_subscription()``."""

    def get_subscription(self):
        return {"tier": "free", "character_count": 10}

    def get(self):
        return {"email": "legacy@example.com"}


def _install_fake_sdk(fake_user):
    fake_sdk = MagicMock()
    fake_sdk.user = fake_user
    wrapper = sdk_client.SDKWrapper.__new__(sdk_client.SDKWrapper)
    wrapper.client = fake_sdk
    wrapper._api_key = "dummy"
    sdk_client.SDKWrapper._instance = wrapper
    return wrapper


@pytest.fixture(autouse=True)
def _reset_sdk():
    yield
    sdk_client.SDKWrapper.reset()


def test_subscription_modern_shape():
    _install_fake_sdk(_FakeUserModern())
    result = user.get_subscription(MagicMock(api_key="dummy"))
    assert result["tier"] == "creator"
    assert result["character_count"] == 1234


def test_subscription_legacy_shape():
    _install_fake_sdk(_FakeUserLegacy())
    result = user.get_subscription(MagicMock(api_key="dummy"))
    assert result["tier"] == "free"


def test_user_info_passthrough():
    _install_fake_sdk(_FakeUserModern())
    result = user.get_user(MagicMock(api_key="dummy"))
    assert result["email"] == "tester@example.com"
