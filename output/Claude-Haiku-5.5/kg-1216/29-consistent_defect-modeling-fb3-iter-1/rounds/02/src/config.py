"""Configuration constants and JSON configuration loading.

The defaults below mirror the values described in the PRD. An optional JSON
file (``dispatch_config.json`` in the working directory) may override the
integer parameters listed in ``DEFAULT_CONFIG``.
"""

import json
import logging
import os

LOGGER = logging.getLogger("dispatch.config")

CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "rider_start_x": 400,
    "rider_start_y": 400,
    "map_size": 800,
    "cell_size": 100,
    "grid_cells": 8,
    "display_size": 16,
    "max_coordinate": 1000,
    "history_limit": 100,
}

# Rider state enumeration.
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


def load_config(path=CONFIG_FILE):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: A new dictionary containing every key of ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        LOGGER.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        LOGGER.warning("Config %s is not a JSON object; using defaults", path)
        return config
    for key in DEFAULT_CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            config[key] = value
    return config
