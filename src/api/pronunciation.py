"""ElevenLabs Pronunciation Dictionaries wrapper."""

from __future__ import annotations

import logging
import typing

from elevenlabs.core import ApiError

from .sdk_client import SDKWrapper

log = logging.getLogger("elevensdk.api.pronunciation")


def list_dictionaries(client: typing.Any) -> typing.List[typing.Dict[str, typing.Any]]:
    """Return the pronunciation dictionaries owned by the account."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    try:
        result = sdk.pronunciation_dictionary.get_all()
        items = getattr(result, "pronunciation_dictionaries", result)
        out: typing.List[typing.Dict[str, typing.Any]] = []
        for item in items or []:
            if hasattr(item, "model_dump"):
                out.append(item.model_dump())
            elif isinstance(item, dict):
                out.append(item)
            else:
                out.append({"id": getattr(item, "id", None), "name": str(item)})
        return out
    except ApiError as exc:
        raise RuntimeError(f"List dictionaries failed: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("List dictionaries failed: %s", exc)
        raise RuntimeError(f"List dictionaries failed: {exc}") from exc


def create_from_rules(
    client: typing.Any,
    name: str,
    rules: typing.List[typing.Dict[str, typing.Any]],
    description: typing.Optional[str] = None,
) -> typing.Dict[str, typing.Any]:
    """Create a new pronunciation dictionary from a list of rule dicts.

    Each rule should be ``{"string_to_replace": "tomato", "alias": "toe-may-toe"}``
    for alias rules, or ``{"string_to_replace": "word", "phoneme": "...", "alphabet": "ipa"}``
    for phoneme rules.
    """
    if not name:
        raise ValueError("name is required")
    if not rules:
        raise ValueError("at least one rule is required")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    try:
        created = sdk.pronunciation_dictionary.add_from_rules(
            name=name,
            rules=rules,
            description=description,
        )
        if hasattr(created, "model_dump"):
            return created.model_dump()
        return {"id": getattr(created, "id", None), "name": name}
    except ApiError as exc:
        raise RuntimeError(f"Create dictionary failed: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Create dictionary failed: %s", exc)
        raise RuntimeError(f"Create dictionary failed: {exc}") from exc


def create_from_file(
    client: typing.Any,
    name: str,
    file_path: str,
    description: typing.Optional[str] = None,
) -> typing.Dict[str, typing.Any]:
    """Create a pronunciation dictionary from a PLS XML file."""
    import os

    if not os.path.exists(file_path):
        raise FileNotFoundError(file_path)

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    try:
        with open(file_path, "rb") as fh:
            created = sdk.pronunciation_dictionary.add_from_file(
                name=name,
                file=fh,
                description=description,
            )
        if hasattr(created, "model_dump"):
            return created.model_dump()
        return {"id": getattr(created, "id", None), "name": name}
    except ApiError as exc:
        raise RuntimeError(f"Create dictionary failed: {getattr(exc, 'body', exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Create dictionary failed: %s", exc)
        raise RuntimeError(f"Create dictionary failed: {exc}") from exc
