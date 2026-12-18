"""Configuration constants for the food delivery dispatch simulator.

Every value below can be overridden through a JSON configuration file loaded
with :func:`load_config`. Only the names listed in ``_OVERRIDABLE`` are accepted
from the file; anything else is ignored.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

# Map geometry: an 800x800 coordinate system split into 8x8 cells of 100 units.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8

# Economy and fleet parameters.
INITIAL_FUNDS = 10000
RIDER_COST = 500
MAX_RIDERS = 10
MAX_ORDERS_PER_RIDER = 3
RIDER_SPEED = 10           # map units per tick (a 100-unit block takes 10 ticks)
LOAD_PENALTY = 200         # distance penalty added per already-assigned order

# Logging and runtime limits.
MAX_RIDER_LOG_ENTRIES = 5000
MAX_TICKS_PER_COMMAND = 10000
DEFAULT_CONFIG_FILE = "dispatch_config.json"
DEFAULT_STATE_FILE = "dispatch_state.json"

_OVERRIDABLE = (
    "MAP_SIZE",
    "CELL_SIZE",
    "INITIAL_FUNDS",
    "RIDER_COST",
    "MAX_RIDERS",
    "MAX_ORDERS_PER_RIDER",
    "RIDER_SPEED",
    "LOAD_PENALTY",
    "MAX_RIDER_LOG_ENTRIES",
    "MAX_TICKS_PER_COMMAND",
)


def load_config(path=DEFAULT_CONFIG_FILE):
    """Load optional parameter overrides from a JSON file.

    Args:
        path: Path to a JSON file containing a flat object of parameter names
            mapped to integer values.

    Returns:
        True if the file existed and was parsed, False otherwise.
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration file %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.error("Configuration file %s must contain a JSON object.", path)
        return False

    applied = []
    for key, value in data.items():
        if key not in _OVERRIDABLE:
            logger.warning("Ignoring unknown configuration key '%s'.", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Configuration key '%s' must be an integer.", key)
            continue
        globals()[key] = value
        applied.append(key)
    logger.info("Loaded configuration from %s: %s", path, ", ".join(applied))
    return True
