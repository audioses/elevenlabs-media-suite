"""ElevenLabs History wrapper - access past generations."""

from __future__ import annotations

import logging
import typing

from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.history")


def list_history(
    client: typing.Any,
    page_size: int = 100,
    start_after_history_item_id: typing.Optional[str] = None,
) -> typing.Dict[str, typing.Any]:
    """Return the paginated generation history."""
    api_key = getattr(client, "api_key", None)
    wrapper = SDKWrapper.get_instance(api_key=api_key)
    try:
        kwargs: typing.Dict[str, typing.Any] = {"page_size": page_size}
        if start_after_history_item_id:
            kwargs["start_after_history_item_id"] = start_after_history_item_id
        # SDK 2.x renamed get_all → list; wrapper helper tries both.
        resp = wrapper.list_history(**kwargs)
        items = getattr(resp, "history", resp)
        serialised: typing.List[typing.Dict[str, typing.Any]] = []
        for item in items or []:
            if hasattr(item, "model_dump"):
                serialised.append(item.model_dump())
            elif isinstance(item, dict):
                serialised.append(item)
            else:
                serialised.append({"history_item_id": getattr(item, "history_item_id", None)})
        return {
            "items": serialised,
            "has_more": getattr(resp, "has_more", False),
            "last_history_item_id": getattr(resp, "last_history_item_id", None),
        }
    except ApiError as exc:
        raise RuntimeError(f"History fetch failed: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("History fetch failed: %s", exc)
        raise RuntimeError(f"History fetch failed: {exc}") from exc


def download_item(client: typing.Any, history_item_id: str) -> bytes:
    """Download the audio bytes for a single history item."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    try:
        stream = sdk.history.get_audio(history_item_id=history_item_id)
        if isinstance(stream, (bytes, bytearray)):
            return bytes(stream)
        return b"".join(stream)
    except Exception as exc:  # noqa: BLE001
        log.exception("Download history item failed: %s", exc)
        raise RuntimeError(f"Download failed: {exc}") from exc


def delete_item(client: typing.Any, history_item_id: str) -> bool:
    """Delete a single history item."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    try:
        sdk.history.delete(history_item_id=history_item_id)
        return True
    except Exception as exc:  # noqa: BLE001
        log.exception("Delete history item failed: %s", exc)
        raise RuntimeError(f"Delete failed: {exc}") from exc
