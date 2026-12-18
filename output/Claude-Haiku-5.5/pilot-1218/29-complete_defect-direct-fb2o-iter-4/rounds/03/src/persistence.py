"""JSON persistence for configuration parameters and system state."""

import json
import logging
import os
import time
from typing import Any, Dict

import config
import globalvar

logger = logging.getLogger(__name__)


def load_config(path: str = config.CONFIG_FILE) -> bool:
    """Load tunable system parameters from a JSON configuration file.

    Unknown keys are ignored and values with the wrong type or a non-positive
    speed are skipped with a warning. The file may either be a flat object or
    contain the parameters under a ``"settings"`` key.

    Args:
        path: Path to the configuration file.

    Returns:
        True if the file was read, False if it is missing or invalid.
    """
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return False
    params = data.get("settings", data) if isinstance(data, dict) else {}
    for key, default in config.DEFAULT_SETTINGS.items():
        if key not in params:
            continue
        value = params[key]
        if isinstance(default, int):
            valid = isinstance(value, int) and not isinstance(value, bool)
            if valid and key == "rider_speed":
                valid = value > 0
        else:
            valid = isinstance(value, str) and value != ""
        if not valid:
            logger.warning("Ignoring invalid configuration value for %s: %r", key, value)
            continue
        config.settings[key] = value
    logger.info("Configuration loaded from %s", path)
    return True


def save_state(path: str = None) -> bool:
    """Write the current system state (funds, riders, orders) to a JSON file.

    The file is written to a temporary path and then atomically moved into
    place to avoid corrupting the previous state on failure.

    Args:
        path: Destination file; defaults to the configured state file.

    Returns:
        True on success, False if the file could not be written.
    """
    path = path or config.settings["state_file"]
    riders = globalvar.get_value("riders", [])
    orders = globalvar.get_value("orders", [])
    data: Dict[str, Any] = {
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tick": globalvar.get_value("tick", 0),
        "funds": globalvar.get_value("funds", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "order_counter": globalvar.get_value("order_counter", 0),
        "settings": dict(config.settings),
        "riders": [
            {
                "rider_id": rider.rider_id,
                "x": rider.x,
                "y": rider.y,
                "speed": rider.speed,
                "state": rider.state,
                "special_case": rider.special_case,
                "order_ids": [order.id for order in rider.orders],
                "log": rider.log,
            }
            for rider in riders
        ],
        "orders": [order.to_dict() for order in orders],
    }
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
    except OSError as exc:
        logger.error("Could not save state to %s: %s", path, exc)
        return False
    logger.info("State saved to %s", path)
    return True
