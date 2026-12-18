"""JSON persistence: configuration loading and state snapshots."""

import json
import logging
import os
from typing import Any, Dict

import globalvar
import system

logger = logging.getLogger(__name__)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    A missing file yields an empty dictionary (defaults are used). Invalid
    files are reported and ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of parameter overrides.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            logger.warning("Configuration file %s must contain a JSON object", path)
            return {}
        return data
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration file %s: %s", path, exc)
        return {}


def build_snapshot() -> Dict[str, Any]:
    """Collect the current system state into a JSON-serialisable dictionary."""
    riders = system.get_riders()
    orders = system.get_orders()
    return {
        "funds": system.get_funds(),
        "current_time": system.get_current_time(),
        "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0) or 0),
        "riders": [
            {
                "rider_id": r.rider_id,
                "x": r.x,
                "y": r.y,
                "speed": r.speed,
                "state": r.state,
                "special_case": r.special_case,
                "order_ids": [o.id for o in r.orders],
                "log": r.log,
            }
            for r in riders
        ],
        "orders": [o.to_dict() for o in orders],
    }


def save_snapshot(path: str) -> str:
    """Write the current state to ``path`` as JSON.

    Args:
        path: Destination file path.

    Returns:
        The path that was written.

    Raises:
        OSError: If the file cannot be written.
    """
    snapshot = build_snapshot()
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2)
    logger.info("Snapshot saved to %s", path)
    return path
