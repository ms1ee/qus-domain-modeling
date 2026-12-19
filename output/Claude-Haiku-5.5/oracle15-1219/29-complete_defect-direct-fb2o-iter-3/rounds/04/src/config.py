"""System-wide configuration constants with optional JSON overrides.

Parameters can be customised by placing a ``config.json`` file next to this
module. Unknown keys are ignored and invalid values fall back to defaults.
"""

import json
import logging
import os

logger = logging.getLogger("dispatch.config")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
STATE_FILE = os.path.join(BASE_DIR, "dispatch_state.json")

DEFAULT_SETTINGS = {
    "map_size": 800,            # coordinate system size (0-800)
    "cell_size": 100,           # size of one grid cell in coordinate units
    "grid_dim": 8,              # grid is grid_dim x grid_dim cells
    "initial_funds": 300,       # funds at system start
    "recruit_threshold": 300,   # funds needed to recruit a rider
    "recruit_cost": 300,        # funds spent per recruited rider
    "order_fee": 100,           # income collected for each accepted order
    "rider_speed": 10,          # default rider speed in units per tick
    "load_penalty": 200,        # assignment penalty per active order of a rider
    "conflict_max_wait": 3,     # ticks a rider waits before forcing through
    "max_route_ticks": 10000,   # safety limit for simulating one order
}

POSITIVE_KEYS = {
    "map_size",
    "cell_size",
    "grid_dim",
    "recruit_cost",
    "rider_speed",
    "max_route_ticks",
}


def load_settings(path=CONFIG_FILE):
    """Load settings from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The effective settings dictionary.
    """
    settings = dict(DEFAULT_SETTINGS)
    if not os.path.exists(path):
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return settings
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults.", path)
        return settings

    for key in DEFAULT_SETTINGS:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Config key '%s' must be an integer; ignored.", key)
            continue
        if value < 0 or (key in POSITIVE_KEYS and value == 0):
            logger.warning("Config key '%s' has invalid value %s; ignored.", key, value)
            continue
        settings[key] = value

    if settings["map_size"] != settings["grid_dim"] * settings["cell_size"]:
        logger.warning("map_size must equal grid_dim * cell_size; using defaults.")
        return dict(DEFAULT_SETTINGS)
    return settings


SETTINGS = load_settings()
