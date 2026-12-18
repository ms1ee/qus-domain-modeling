"""JSON persistence of configuration, riders and order history."""

import json
import logging
from copy import deepcopy
from typing import Any, Dict

from config import DEFAULT_CONFIG
from globalvar import get_value

LOGGER = logging.getLogger(__name__)


def build_snapshot() -> Dict[str, Any]:
    """Collect the system state into a JSON-serialisable dictionary."""
    riders = get_value("riders") or []
    orders = get_value("orders") or []
    return {
        "config": get_value("config") or deepcopy(DEFAULT_CONFIG),
        "funds": get_value("funds") or 0,
        "current_tick": get_value("current_tick") or 0,
        "rider_id_counter": get_value("rider_id_counter") or 0,
        "riders": [r.to_dict() for r in riders],
        "orders": [o.to_dict() for o in orders],
    }


def save_state(path: str) -> None:
    """Write the current system state to ``path`` as JSON.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    snapshot = build_snapshot()
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2)
    LOGGER.info("State saved to %s", path)
