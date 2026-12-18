"""Snapshot persistence: writes the system state to a JSON file."""

import json
import logging
import os
from typing import Any, Dict

from globalvar import get_value

logger = logging.getLogger(__name__)


def build_snapshot() -> Dict[str, Any]:
    """Build a JSON-compatible snapshot of the current system state.

    Returns:
        A dictionary with funds, tick, riders and order history.
    """
    riders = []
    for rider in get_value("riders", []) or []:
        riders.append({
            "rider_id": rider.rider_id,
            "x": rider.x,
            "y": rider.y,
            "speed": rider.speed,
            "state": rider.state,
            "special_case": rider.special_case,
            "orders": [order.id for order in rider.orders],
            "log": rider.log,
        })
    orders = [order.to_dict() for order in get_value("orders", []) or []]
    return {
        "funds": get_value("funds", 0),
        "tick": get_value("tick", 0),
        "rider_id_counter": get_value("rider_id_counter", 0),
        "riders": riders,
        "orders": orders,
    }


def save_state(path: str) -> bool:
    """Write the system snapshot to ``path`` atomically.

    Args:
        path: Destination JSON file.

    Returns:
        True on success, False if the file could not be written.
    """
    temp_path = path + ".tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(build_snapshot(), handle, indent=2)
        os.replace(temp_path, path)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("could not save state to %s: %s", path, exc)
        return False
