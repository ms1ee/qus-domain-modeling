"""System-wide constants and JSON configuration handling.

This module holds the grid geometry, economic parameters and default
simulation settings. Parameters can be overridden through a JSON
configuration file, and the complete system state can be saved to JSON.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

# Map geometry: an 800x800 coordinate system split into an 8x8 grid of
# 100x100 cells. Streets run through cell centres (x or y = 50 + 100k).
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = CELL_SIZE // 2

# Economics and recruitment.
INITIAL_FUNDS = 300
ORDER_FEE = 100
RIDER_RECRUIT_THRESHOLD = 300
RIDER_RECRUIT_COST = 300

# Rider defaults.
DEFAULT_RIDER_SPEED = 10          # units per tick
SPAWN_POSITION = (450, 450)       # centre of the grid cell at the map centre

# Files.
DEFAULT_CONFIG_FILE = "dispatch_config.json"
DEFAULT_STATE_FILE = "dispatch_state.json"

# Safety limit for a single "tick" command.
MAX_TICKS_PER_COMMAND = 10000


def default_config():
    """Return a fresh dictionary holding the default system parameters.

    Returns:
        dict: Parameter name to value mapping.
    """
    return {
        "map_size": MAP_SIZE,
        "cell_size": CELL_SIZE,
        "grid_size": GRID_SIZE,
        "initial_funds": INITIAL_FUNDS,
        "order_fee": ORDER_FEE,
        "recruit_threshold": RIDER_RECRUIT_THRESHOLD,
        "recruit_cost": RIDER_RECRUIT_COST,
        "rider_speed": DEFAULT_RIDER_SPEED,
        "spawn_position": list(SPAWN_POSITION),
    }


def load_config(path=DEFAULT_CONFIG_FILE):
    """Load system parameters from a JSON file, falling back to defaults.

    The file may either be a flat mapping of parameters or a mapping with a
    ``"parameters"`` key. Unknown keys and keys with a mismatching type are
    ignored. Missing or unreadable files yield the default configuration.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        dict: The effective configuration.
    """
    cfg = default_config()
    if not os.path.exists(path):
        logger.info("Configuration file %s not found; using defaults.", path)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return cfg

    if not isinstance(data, dict):
        logger.warning("Configuration %s is not a JSON object.", path)
        return cfg
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        return cfg

    for key, default_value in cfg.items():
        if key in params and type(params[key]) is type(default_value):
            cfg[key] = params[key]
        elif key in params:
            logger.warning("Ignoring config key %r with wrong type.", key)
    return cfg


def save_json(data, path):
    """Write a dictionary to a JSON file.

    Args:
        data (dict): Serialisable data.
        path (str): Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
