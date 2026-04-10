"""ElevenLabs account / subscription info wrapper.

Uses the shim in :mod:`sdk_client` so it works across SDK 1.x (where the
method lived on ``user`` as ``get_subscription``) and 2.x (where it was
relocated to ``user.subscription.get``).
"""

from __future__ import annotations

import logging
import typing

from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.user")


def _dump(obj: typing.Any) -> typing.Dict[str, typing.Any]:
    if obj is None:
        return {}
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if isinstance(obj, dict):
        return obj
    return {"raw": str(obj)}


def get_user(client: typing.Any) -> typing.Dict[str, typing.Any]:
    """Return account profile information."""
    api_key = getattr(client, "api_key", None)
    wrapper = SDKWrapper.get_instance(api_key=api_key)
    try:
        return _dump(wrapper.get_user())
    except Exception as exc:  # noqa: BLE001
        log.exception("Get user failed: %s", exc)
        raise RuntimeError(f"Get user failed: {exc}") from exc


def get_subscription(client: typing.Any) -> typing.Dict[str, typing.Any]:
    """Return subscription / usage information."""
    api_key = getattr(client, "api_key", None)
    wrapper = SDKWrapper.get_instance(api_key=api_key)
    try:
        return _dump(wrapper.get_subscription())
    except Exception as exc:  # noqa: BLE001
        log.exception("Get subscription failed: %s", exc)
        raise RuntimeError(f"Get subscription failed: {exc}") from exc
