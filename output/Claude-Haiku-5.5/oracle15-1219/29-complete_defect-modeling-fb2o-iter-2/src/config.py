"""Configuration handling for the food delivery dispatch simulator.

Map geometry is fixed by the PRD (800x800 units split into 100x100 cells).
Economic and movement parameters can be customised through ``config.json``
located next to this file.
"""

import json
import logging
import os

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE

# Default rider spawn point: centre of the middle grid cell of the 8x8 map,
# using index GRID_DIMENSION // 2 - 1 = 3 -> centre (350, 350).
DEFAULT_RIDER_X = (GRID_DIMENSION // 2 - 1) * CELL_SIZE + CELL_SIZE // 2
DEFAULT_RIDER_Y = (GRID_DIMENSION // 2 - 1) * CELL_SIZE + CELL_SIZE // 2

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 10,
    "max_ticks_per_order": 2000,
    "history_size": 100,
    "state_file": "dispatch_state.json",
}

POSITIVE_KEYS = ("rider_speed", "max_ticks_per_order", "history_size")

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def load_config(path=CONFIG_PATH):
    """Load system parameters from a JSON file, falling back to defaults.

    Invalid or missing entries are ignored and reported in the log.

    Args:
        path (str): Location of the JSON configuration file.

    Returns:
        dict: A complete configuration dictionary.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        logger.info("Config file %s not found; using default parameters.", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config file %s must contain a JSON object; using defaults.", path)
        return config

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if type(value) is not type(default):
            logger.warning("Config key '%s' has invalid type; using default.", key)
            continue
        if key in POSITIVE_KEYS and value <= 0:
            logger.warning("Config key '%s' must be positive; using default.", key)
            continue
        config[key] = value
    return config


def active_config():
    """Return the configuration currently registered in the global store.

    Returns:
        dict: The active configuration, or ``DEFAULT_CONFIG`` if none is set.
    """
    cfg = globalvar.get_value("config")
    return cfg if cfg is not None else DEFAULT_CONFIG
