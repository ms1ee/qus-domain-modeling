"""Static map constants and tunable system parameters.

Tunable parameters can be overridden with a JSON configuration file whose
optional ``"system"`` object may contain any of the keys in DEFAULT_PARAMS.
"""

import json
import logging
import os

from globalvar import get_value

logger = logging.getLogger(__name__)

MAP_SIZE = 800            # Map width and height in coordinate units
CELL_SIZE = 100           # Size of one grid cell in coordinate units
GRID_SIZE = 8             # Number of cells per row/column (8x8 grid)
DEFAULT_CONFIG_PATH = "config.json"

DEFAULT_PARAMS = {
    "initial_funds": 300,       # Funds at startup (300 recruits one rider)
    "recruit_threshold": 300,   # Funds needed to automatically recruit a rider
    "recruit_cost": 300,        # Funds consumed by each recruitment
    "rider_speed": 1,           # Movement speed in units per tick
    "delivery_fee": 100,        # Funds earned for each completed delivery
    "load_penalty": 150,        # Assignment penalty per already-assigned order
    "block_wait_limit": 3,      # Ticks a rider waits behind another rider
}


def load_params(path=DEFAULT_CONFIG_PATH) -> dict:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path of the JSON configuration file. A missing or unreadable
            file is not fatal; defaults are used instead.

    Returns:
        A dictionary containing every key of DEFAULT_PARAMS.
    """
    params = dict(DEFAULT_PARAMS)
    if not path or not os.path.exists(path):
        logger.info("No configuration file found; using default parameters.")
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return params

    section = data.get("system", data) if isinstance(data, dict) else {}
    if not isinstance(section, dict):
        logger.warning("Invalid 'system' section in %s; using defaults.", path)
        return params

    for key, default in DEFAULT_PARAMS.items():
        value = section.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Parameter %s must be an integer; using %s.", key, default)
            value = default
        params[key] = value
    return params


def param(name: str) -> int:
    """Return the value of a tunable parameter.

    Args:
        name: Key of the parameter, e.g. ``"rider_speed"``.

    Returns:
        The integer value currently in effect.
    """
    params = get_value("params") or DEFAULT_PARAMS
    return int(params.get(name, DEFAULT_PARAMS[name]))
