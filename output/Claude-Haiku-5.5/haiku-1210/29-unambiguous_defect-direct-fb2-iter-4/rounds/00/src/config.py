"""Configuration parameters for the food delivery dispatch simulator.

All tunable values live in the module-level ``PARAMS`` dictionary. They can be
overridden at start-up by a JSON configuration file (see :func:`load_config`).
"""

import json
import logging
import os

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG_FILE = "dispatch_config.json"

PARAMS = {
    "map_size": 800,            # coordinate range is 0..map_size
    "cell_size": 100,           # each grid cell is cell_size x cell_size
    "grid_cells": 8,            # 8x8 cells -> 9x9 street intersections
    "initial_funds": 2000,      # system funds at start-up
    "rider_cost": 300,          # cost deducted per recruited rider
    "max_riders": 12,           # upper bound on the rider fleet
    "max_orders_per_rider": 3,  # maximum simultaneous orders per rider
    "load_penalty": 150,        # assignment penalty per already-held order
    "speed_min": 60,            # rider speed range (units per tick)
    "speed_max": 120,
    "max_run_ticks": 2000,      # safety limit for the 'run' command
    "state_file": "dispatch_state.json",
}


def load_config(path=DEFAULT_CONFIG_FILE):
    """Load parameter overrides from a JSON file.

    Only keys that already exist in ``PARAMS`` and carry a value of the same
    type are accepted. Invalid entries are logged and ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read successfully, False otherwise.
    """
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return False

    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return False

    for key, value in data.items():
        if key not in PARAMS:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        expected = type(PARAMS[key])
        if isinstance(value, bool) or not isinstance(value, expected):
            logger.warning("Ignoring '%s': expected %s", key, expected.__name__)
            continue
        PARAMS[key] = value

    if PARAMS["speed_min"] > PARAMS["speed_max"]:
        PARAMS["speed_min"], PARAMS["speed_max"] = (
            PARAMS["speed_max"],
            PARAMS["speed_min"],
        )
    if PARAMS["cell_size"] <= 0 or PARAMS["map_size"] % PARAMS["cell_size"]:
        logger.warning("cell_size must divide map_size; restoring defaults")
        PARAMS["cell_size"] = 100
        PARAMS["map_size"] = 800
        PARAMS["grid_cells"] = 8
    logger.info("Configuration loaded from %s", path)
    return True
