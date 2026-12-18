"""JSON persistence of system parameters, rider information and order history."""

from __future__ import annotations

import json
import logging
import os

import globalvar

logger = logging.getLogger(__name__)

STATE_FORMAT_VERSION = 1


def build_snapshot() -> dict:
    """Build a JSON-serializable snapshot of the current system state.

    Returns:
        Dictionary containing parameters, riders (with logs) and orders.
    """
    riders = []
    for rider in globalvar.get_value("riders", []):
        riders.append(
            {
                "rider_id": rider.rider_id,
                "x": rider.x,
                "y": rider.y,
                "speed": rider.speed,
                "state": rider.state,
                "orders": [o.id for o in rider.orders],
                "special_case": rider.special_case,
                "distance_travelled": rider.distance_travelled,
                "log": rider.log,
            }
        )
    orders = [o.to_dict() for o in globalvar.get_value("orders", [])]
    return {
        "version": STATE_FORMAT_VERSION,
        "parameters": {
            "tick": globalvar.get_value("tick", 0),
            "funds": globalvar.get_value("funds", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_id_counter": globalvar.get_value("order_id_counter", 0),
        },
        "riders": riders,
        "orders": orders,
        "command_history": list(globalvar.get_value("command_history", [])),
    }


def save_state(path: str) -> str:
    """Write the system snapshot to a JSON file atomically.

    Args:
        path: Destination file path.

    Returns:
        Absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    snapshot = build_snapshot()
    abs_path = os.path.abspath(path)
    directory = os.path.dirname(abs_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = abs_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2)
    os.replace(tmp_path, abs_path)
    logger.info("State saved to %s", abs_path)
    return abs_path
