"""Emergency switch: ``MATCHER_MODE=deterministic_only`` turns the ML and LLM layers off.

The variable belongs to the server process, so changing it needs a restart. RUNBOOK.md has the
exact commands.
"""

import logging
import os
from typing import Literal

Mode = Literal["hybrid", "deterministic_only"]

logger = logging.getLogger("uvicorn.error")  # uvicorn's own log, visible by default


def current_mode() -> Mode:
    """Read ``MATCHER_MODE``. Unset or empty means ``hybrid``.

    An unknown value means ``deterministic_only``: someone who mistypes the switch during an
    incident should get the safe mode, not a server that refuses to start or that ignores them.
    """
    value = os.environ.get("MATCHER_MODE", "").strip().lower()
    if value in ("", "hybrid"):
        return "hybrid"
    if value != "deterministic_only":
        logger.error("MATCHER_MODE has an unknown value, using deterministic_only")
    return "deterministic_only"
