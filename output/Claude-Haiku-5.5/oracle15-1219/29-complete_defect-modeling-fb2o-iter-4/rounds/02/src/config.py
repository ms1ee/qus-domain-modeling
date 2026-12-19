"""System configuration constants and JSON configuration loading.

Fixed map geometry (8x8 grid, 100-unit cells, 800x800 coordinate space) is
defined as module constants. Tunable economic and movement parameters live in
``PARAMS`` and can be overridden through a JSON configuration file.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE  # 800 units
COORD_MIN = 0
COORD_MAX = MAP_SIZE

DEFAULT_CONFIG_FILE = "dispatch_config.json"

DEFAULTS = {
    "initial_funds": 300,        # funds at system startup
    "rider_cost": 300,           # funds consumed when a rider is recruited
    "recruit_threshold": 300,    # funds level that triggers recruitment
    "order_fee": 150,            # funds collected for each placed order
    "default_rider_speed": 100,  # units moved per tick (one grid cell)
    "load_penalty": 100,         # score penalty per active order in assignment
}

PARAMS = dict(DEFAULTS)

_POSITIVE_KEYS = ("rider_cost", "default_rider_speed")


def load_config(path=DEFAULT_CONFIG_FILE):
    """Load parameter overrides from a JSON file.

    The file may either be a flat JSON object of parameter names, or an object
    containing a ``"parameters"`` section (the format written by state saves).
    Invalid entries are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read successfully, False otherwise.
    """
    if not os.path.exists(path):
        logger.info("Configuration file %s not found; using defaults.", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return False

    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object.", path)
        return False

    section = data.get("parameters", data)
    if not isinstance(section, dict):
        logger.warning("'parameters' in %s must be a JSON object.", path)
        return False

    applied = 0
    for key in DEFAULTS:
        if key not in section:
            continue
        value = section[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            logger.warning("Ignoring invalid value for %s: %r", key, value)
            continue
        if key in _POSITIVE_KEYS and value <= 0:
            logger.warning("Parameter %s must be positive; got %r", key, value)
            continue
        PARAMS[key] = value
        applied += 1
    logger.info("Loaded %d parameter override(s) from %s.", applied, path)
    return True
