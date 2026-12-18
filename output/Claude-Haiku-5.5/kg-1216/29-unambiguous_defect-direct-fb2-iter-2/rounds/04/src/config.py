"""System-wide constants and configurable parameters.

The map is an 800x800 coordinate space divided into an 8x8 grid of
100x100 cells. Grid lines (coordinates that are multiples of 100) are the
streets along which riders travel. Cell centres (50, 150, ..., 750) are the
restaurant and customer locations; input coordinates are snapped to them.

Parameters listed in CONFIGURABLE_PARAMS can be overridden by a JSON file
(see load_json_config).
"""

import json
import logging

logger = logging.getLogger(__name__)

# Map geometry ---------------------------------------------------------------
MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
HALF_CELL = CELL_SIZE // 2

# Economy and fleet ----------------------------------------------------------
INITIAL_FUNDS = 1000
RECRUIT_COST = 200
MAX_RIDERS = 10

# Rider defaults -------------------------------------------------------------
# A newly created rider starts at a road point: a point that is not at an
# integer-hundred coordinate (those are restaurant/customer positions), and
# moves at a fixed, reasonable speed unless explicit values are supplied.
DEFAULT_RIDER_SPEED = 10
DEFAULT_SPAWN_X = 150
DEFAULT_SPAWN_Y = 150
MIN_RIDER_SPEED = 30
MAX_RIDER_SPEED = 60

# Assignment -----------------------------------------------------------------
LOAD_PENALTY = 200
MAX_ORDERS_PER_RIDER = 3

# Persistence ----------------------------------------------------------------
DEFAULT_CONFIG_PATH = "food_dispatch_config.json"
DEFAULT_SNAPSHOT_PATH = "dispatch_snapshot.json"

CONFIGURABLE_PARAMS = frozenset({
    "INITIAL_FUNDS",
    "RECRUIT_COST",
    "MAX_RIDERS",
    "DEFAULT_RIDER_SPEED",
    "DEFAULT_SPAWN_X",
    "DEFAULT_SPAWN_Y",
    "MIN_RIDER_SPEED",
    "MAX_RIDER_SPEED",
    "LOAD_PENALTY",
    "MAX_ORDERS_PER_RIDER",
})


def load_json_config(path=DEFAULT_CONFIG_PATH):
    """Load system parameter overrides from a JSON file.

    The file must contain a JSON object whose keys are names from
    CONFIGURABLE_PARAMS. Unknown keys are ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read and applied, False otherwise.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return False

    module_globals = globals()
    for key, value in data.items():
        if key not in CONFIGURABLE_PARAMS:
            logger.debug("Ignoring unknown configuration key %s", key)
            continue
        try:
            module_globals[key] = int(value)
        except (TypeError, ValueError):
            logger.warning("Invalid value for %s: %r", key, value)
    return True
