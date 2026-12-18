"""JSON configuration loading and state persistence."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import globalvar

logger = logging.getLogger("dispatch.persistence")

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(PACKAGE_DIR, "config.json")

DEFAULT_CONFIG: dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_funds_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "rider_start_x": 400,
    "rider_start_y": 400,
    "map_size": 800,
    "cell_size": 100,
    "log_level": "WARNING",
}


def load_config(path: str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Malformed files are logged and defaults are used.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A new dictionary containing all configuration keys.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return config
    for key, value in data.items():
        if key in DEFAULT_CONFIG:
            config[key] = value
        else:
            logger.warning("Ignoring unknown configuration key %r", key)
    return config


def save_state(path: str) -> None:
    """Write the full simulation state (config, funds, riders, orders) to JSON.

    The file is written atomically via a temporary file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    state = {
        "config": globalvar.get_value("config"),
        "system_funds": globalvar.get_value("system_funds"),
        "current_tick": globalvar.get_value("current_tick"),
        "riders": [r.to_dict() for r in globalvar.get_value("riders") or []],
        "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
    }
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)
