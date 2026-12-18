"""JSON persistence for system parameters, riders and order history."""

import json
import logging
import os

import globalvar

logger = logging.getLogger("dispatch.config")


def load_config(path):
    """Load a JSON configuration file.

    Args:
        path: File path.

    Returns:
        Parsed dictionary, or an empty dict if the file does not exist or is
        invalid.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return {}


def apply_config(path):
    """Apply integer system parameters from a JSON configuration file.

    Only keys already known to the system are updated.

    Args:
        path: Configuration file path.

    Returns:
        Number of parameters updated.
    """
    data = load_config(path)
    params = globalvar.get_value("params", {})
    updated = 0
    for key, value in data.get("params", {}).items():
        if key in params and isinstance(value, int) and not isinstance(value, bool):
            params[key] = value
            updated += 1
    return updated


def save_state(path):
    """Write the current system state to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        The path written.

    Raises:
        OSError: If the file cannot be written.
    """
    riders = globalvar.get_value("riders", [])
    orders = globalvar.get_value("orders", [])
    state = {
        "params": globalvar.get_value("params", {}),
        "funds": globalvar.get_value("funds", 0),
        "tick": globalvar.get_value("tick", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "riders": [rider.to_dict() for rider in riders],
        "orders": [order.to_dict() for order in orders],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
    logger.info("State saved to %s", path)
    return path
