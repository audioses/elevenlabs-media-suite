"""Centralized logging for the ElevenLabs desktop app.

A single call to :func:`configure` wires up console + rotating file
logging. All modules should use ``logging.getLogger("elevensdk.<area>")``
so that records flow through the configured handlers.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import typing

_LOG_NAME = "elevensdk"
_configured = False


def _log_dir() -> str:
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "ElevenLabsDesktop", "logs")
    elif sys.platform == "darwin":
        path = os.path.expanduser("~/Library/Logs/ElevenLabsDesktop")
    else:
        path = os.path.expanduser("~/.local/share/ElevenLabsDesktop/logs")
    os.makedirs(path, exist_ok=True)
    return path


def configure(level: int = logging.INFO) -> logging.Logger:
    """Configure the root app logger. Idempotent."""
    global _configured
    logger = logging.getLogger(_LOG_NAME)
    if _configured:
        return logger

    logger.setLevel(level)
    logger.propagate = False

    fmt = logging.Formatter(
        "%(asctime)s %(levelname)-5s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.setLevel(level)
    logger.addHandler(console)

    try:
        file_handler = logging.handlers.RotatingFileHandler(
            os.path.join(_log_dir(), "app.log"),
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(fmt)
        file_handler.setLevel(level)
        logger.addHandler(file_handler)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not attach file logger: %s", exc)

    _configured = True
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a sub-logger under the app namespace."""
    return logging.getLogger(f"{_LOG_NAME}.{name}")


class UILogBridge:
    """Forwards log records into a wxPython ``TextCtrl``.

    The bridge is created on the UI thread and :meth:`attach` installs a
    ``logging.Handler`` that uses ``wx.CallAfter`` so all UI updates happen
    on the main thread.
    """

    def __init__(self, text_ctrl: typing.Any) -> None:
        self.text_ctrl = text_ctrl
        self._handler: typing.Optional[logging.Handler] = None

    def attach(self, level: int = logging.INFO) -> None:
        import wx  # imported lazily so tests don't need wx

        bridge = self

        class _Handler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                try:
                    msg = self.format(record)
                except Exception:  # noqa: BLE001
                    msg = record.getMessage()
                try:
                    wx.CallAfter(bridge._append, msg)
                except Exception:  # noqa: BLE001
                    pass

        handler = _Handler()
        handler.setLevel(level)
        handler.setFormatter(
            logging.Formatter("[%(asctime)s] %(message)s", datefmt="%H:%M:%S")
        )
        logging.getLogger(_LOG_NAME).addHandler(handler)
        self._handler = handler

    def detach(self) -> None:
        if self._handler is None:
            return
        logging.getLogger(_LOG_NAME).removeHandler(self._handler)
        self._handler = None

    def _append(self, msg: str) -> None:
        try:
            self.text_ctrl.AppendText(msg + "\n")
        except Exception:  # noqa: BLE001
            pass
