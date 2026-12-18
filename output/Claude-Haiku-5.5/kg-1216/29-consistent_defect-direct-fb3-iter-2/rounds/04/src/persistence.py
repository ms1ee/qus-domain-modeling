"""Configuration loading and JSON persistence of system state."""

import json
import logging
import os
from typing import Any, Dict, Optional

import globalvar

logger = logging.getLogger(__name__)

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "system_funds": 1000,
    "rider_speed": 10,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "state_file": "dispatch_state.json",
    "log_file": "dispatch.log",
}

_APPLIED_KEYS = ("system_funds", "rider_speed",
                 "recruit_threshold", "recruit_cost")


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Missing or malformed files fall back to the defaults.

    Args:
        path: Path of the configuration file; defaults to config.json next
            to this module.

    Returns:
        Merged configuration dictionary.
    """
    path = path or CONFIG_PATH
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("No configuration file at %s; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return config
    if isinstance(data, dict):
        config.update(data)
    else:
        logger.warning("Configuration %s is not a JSON object", path)
    return config


def apply_config(config: Dict[str, Any]) -> None:
    """Copy numeric system parameters from ``config`` into globalvar.

    Args:
        config: Configuration dictionary.
    """
    for key in _APPLIED_KEYS:
        if key not in config:
            continue
        try:
            value = int(config[key])
        except (TypeError, ValueError):
            logger.warning("Invalid value for %s: %r", key, config[key])
            continue
        globalvar.set_value(key, value)


def build_state_snapshot() -> Dict[str, Any]:
    """Collect funds, clock, riders and orders into one dictionary."""
    riders = globalvar.get_value("riders", [])
    orders = globalvar.get_value("orders", [])
    rider_data = []
    for rider in riders:
        entry = rider.to_dict()
        entry["log"] = rider.log
        rider_data.append(entry)
    return {
        "system_funds": globalvar.get_value("system_funds"),
        "tick": globalvar.get_value("tick"),
        "rider_id_counter": globalvar.get_value("rider_id_counter"),
        "riders": rider_data,
        "orders": [order.to_dict() for order in orders],
    }


def save_state(path: str) -> bool:
    """Write the current system state to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        True on success, False if the file could not be written.
    """
    try:
        snapshot = build_state_snapshot()
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, indent=2)
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
        return False
    logger.info("State saved to %s", path)
    return True
