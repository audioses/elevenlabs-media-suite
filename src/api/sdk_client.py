"""Thin singleton wrapper around the ElevenLabs native SDK client.

In SDK 2.x several endpoints were renamed (``get_all`` → ``list``,
``user.get_subscription`` → ``user.subscription.get``). Rather than
touching every call site we centralise the compatibility shim here.
"""

from __future__ import annotations

import logging
import typing

from elevenlabs.client import ElevenLabs

try:
    from config.storage import load_api_key
except ImportError:  # pragma: no cover - fallback for nested imports
    from ..config.storage import load_api_key  # type: ignore


log = logging.getLogger("elevensdk.api.sdk_client")


class SDKWrapper:
    """Singleton wrapper holding a single ``ElevenLabs`` client."""

    _instance: "typing.Optional[SDKWrapper]" = None

    def __init__(self, api_key: str) -> None:
        self.client = ElevenLabs(api_key=api_key)
        self.logger = logging.getLogger("elevenlabs_sdk")
        self._api_key = api_key

    # ------------------------------------------------------------------
    # Singleton management
    # ------------------------------------------------------------------
    @classmethod
    def get_instance(cls, api_key: typing.Optional[str] = None) -> "SDKWrapper":
        if not api_key:
            api_key = load_api_key()

        if cls._instance is None:
            if not api_key:
                raise ValueError("API key required for initialization")
            cls._instance = cls(api_key)

        if api_key and cls._instance._api_key != api_key:
            cls._instance = cls(api_key)

        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Clear the cached singleton. Used by tests."""
        cls._instance = None

    @property
    def sdk(self) -> ElevenLabs:
        return self.client

    @property
    def api_key(self) -> str:
        return self._api_key

    # ------------------------------------------------------------------
    # Compatibility shims — try each candidate name in order
    # ------------------------------------------------------------------
    @staticmethod
    def call_first(obj: typing.Any, names: typing.Sequence[str], *args, **kwargs) -> typing.Any:
        """Call the first attribute in ``names`` that exists on ``obj``.

        Useful when the SDK renames a method between versions (e.g.
        ``get_all`` → ``list``).
        """
        last_err: typing.Optional[Exception] = None
        for name in names:
            fn = getattr(obj, name, None)
            if fn is None or not callable(fn):
                continue
            try:
                return fn(*args, **kwargs)
            except TypeError as exc:
                # signature mismatch — try next candidate
                last_err = exc
                continue
        if last_err is not None:
            raise last_err
        raise AttributeError(
            f"None of {list(names)} are callable on {type(obj).__name__}"
        )

    # Convenience helpers used by the API modules.
    def list_voices(self) -> typing.Any:
        return self.call_first(self.sdk.voices, ("get_all", "search"))

    def list_models(self) -> typing.Any:
        return self.call_first(self.sdk.models, ("list", "get_all"))

    def list_history(self, **kwargs) -> typing.Any:
        return self.call_first(self.sdk.history, ("list", "get_all"), **kwargs)

    def get_subscription(self) -> typing.Any:
        user = self.sdk.user
        # New SDK: user.subscription.get() — legacy: user.get_subscription()
        sub = getattr(user, "subscription", None)
        if sub is not None and hasattr(sub, "get"):
            return sub.get()
        return self.call_first(user, ("get_subscription",))

    def get_user(self) -> typing.Any:
        return self.call_first(self.sdk.user, ("get",))
