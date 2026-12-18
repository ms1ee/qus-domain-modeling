"""Central configuration constants for the food delivery dispatch simulator.

All numeric parameters live here so that they can be tuned in one place.
Values may be overridden at startup by a JSON file (``config.json``) through
:func:`load_config`. Modules read these values at runtime via ``config.NAME``
so that overrides take effect.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

# Map geometry (800x800 units, 8x8 cells of 100x100 units).
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
POINT_STEP = 50          # Lattice spacing used by the path planner.
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Economy and recruitment.
INITIAL_FUNDS = 5000
RECRUITMENT_COST = 500
DELIVERY_FEE = 120
MAX_RIDERS = 20
MAX_ORDERS_PER_RIDER = 3
RECRUIT_DISTANCE_THRESHOLD = 400
LOAD_PENALTY = 150

# Rider behaviour. Speeds must be multiples of POINT_STEP.
SPEED_OPTIONS = (50, 100, 150)
TURN_PENALTY = 25
MAX_WAIT_TICKS = 2

# Rider states.
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

# Map symbols.
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "M"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"
SYMBOL_STREET_H = "-"
SYMBOL_STREET_V = "|"
SYMBOL_INTERSECTION = "+"
SYMBOL_EMPTY = " "

# Files and interaction.
STATE_FILE = "dispatch_state.json"
CONFIG_FILE = "config.json"
LOG_FILE = "dispatch.log"
MAX_TICKS_PER_COMMAND = 1000
HISTORY_LIMIT = 100

_OVERRIDABLE = {
    "MAP_SIZE", "CELL_SIZE", "GRID_SIZE", "POINT_STEP", "INITIAL_FUNDS",
    "RECRUITMENT_COST", "DELIVERY_FEE", "MAX_RIDERS", "MAX_ORDERS_PER_RIDER",
    "RECRUIT_DISTANCE_THRESHOLD", "LOAD_PENALTY", "SPEED_OPTIONS",
    "TURN_PENALTY", "MAX_WAIT_TICKS", "STATE_FILE", "LOG_FILE",
    "MAX_TICKS_PER_COMMAND", "HISTORY_LIMIT",
}


def load_config(path=CONFIG_FILE):
    """Load parameter overrides from a JSON file.

    Only known upper-case parameter names listed in ``_OVERRIDABLE`` are
    applied. Missing files are ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The raw parsed configuration (empty if the file is absent or
        invalid).
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return {}
    module_globals = globals()
    for key, value in data.items():
        if key in _OVERRIDABLE:
            if isinstance(value, list):
                value = tuple(value)
            module_globals[key] = value
            logger.info("Configuration override %s=%r", key, value)
    return data
