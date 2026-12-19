"""Configuration for the food delivery dispatch simulator.

Parameters are read from ``config.json`` located next to this module.
Missing or invalid entries fall back to the defaults defined here.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 500,
    "recruit_min_funds": 300,
    "rider_speed": 10,
    "rider_start_x": 400,
    "rider_start_y": 400,
    "map_size": 800,
    "cell_size": 100,
    "max_wait_ticks": 3,
    "coord_min": 0,
    "coord_max": 800,
    "max_log_entries": 10000,
    "log_level": "WARNING",
}


def load_config(path=CONFIG_PATH):
    """Load configuration values from a JSON file.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        dict: Effective configuration (file values override defaults).
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read configuration %s (%s); using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Configuration %s must hold a JSON object; using defaults.", path)
        return config
    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, type(default)):
            config[key] = value
        else:
            logger.warning("Ignoring config key %r: expected %s.", key, type(default).__name__)
    if config["cell_size"] <= 0 or config["map_size"] % config["cell_size"] != 0:
        logger.warning("map_size must be a multiple of cell_size; using defaults.")
        return dict(DEFAULT_CONFIG)
    return config


CONFIG = load_config()

INITIAL_FUNDS = int(CONFIG["initial_funds"])
RECRUIT_COST = int(CONFIG["recruit_cost"])
RECRUIT_MIN_FUNDS = int(CONFIG["recruit_min_funds"])
RIDER_SPEED = int(CONFIG["rider_speed"])
RIDER_START_X = int(CONFIG["rider_start_x"])
RIDER_START_Y = int(CONFIG["rider_start_y"])
MAP_SIZE = int(CONFIG["map_size"])
CELL_SIZE = int(CONFIG["cell_size"])
GRID_SIZE = MAP_SIZE // CELL_SIZE
MAX_WAIT_TICKS = int(CONFIG["max_wait_ticks"])
COORD_MIN = int(CONFIG["coord_min"])
COORD_MAX = int(CONFIG["coord_max"])
MAX_LOG_ENTRIES = int(CONFIG["max_log_entries"])
LOG_LEVEL = str(CONFIG["log_level"])
