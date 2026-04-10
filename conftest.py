"""Pytest root conftest.

Adds ``src/`` to ``sys.path`` so tests can ``from api import ...`` /
``from config import ...`` the same way the running app does. This is
also declared in ``pyproject.toml`` under ``[tool.pytest.ini_options]``
but we keep the shim here for anyone running ``pytest`` from an older
version that predates the ``pythonpath`` option.
"""

from __future__ import annotations

import os
import sys

_SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
