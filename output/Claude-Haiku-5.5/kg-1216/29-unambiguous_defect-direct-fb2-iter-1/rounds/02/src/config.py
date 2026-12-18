"""Configuration constants and JSON configuration loading.

Fixed map geometry lives here as constants. Tunable simulation parameters can be
overridden from a JSON file via :func:`load_config`. Other modules must read
tunable values as ``config.NAME`` at run time (not copy them at import time) so
that overrides take effect.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Fixed map geometry: an 800x800 unit map made of 8x8 cells of 100x100 units.
# ---------------------------------------------------------------------------
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
COORD_MIN = 0
COORD_MAX = MAP_SIZE
CELL_HALF = CELL_SIZE // 2
GRID_LINES = tuple(range(0, MAP_SIZE + 1, CELL_SIZE))

# ---------------------------------------------------------------------------
# Tunable simulation parameters (may be overridden by config.json).
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 1000          # starting system funds
RIDER_RECRUIT_COST = 100      # cost deducted for each newly recruited rider
MAX_RIDERS = 10               # upper bound on simultaneous riders
DELIVERY_FEE = 50             # revenue credited for each completed delivery
RIDER_OPERATING_COST = 1      # cost per busy rider per tick
MIN_SPEED = 5                 # minimum rider speed (units per tick)
MAX_SPEED = 10                # maximum rider speed (units per tick)
MAX_ACTIVE_ORDERS = 3         # maximum orders a rider may hold at once
LOAD_PENALTY = 25             # score penalty per order already held by a rider
DEADLOCK_WAIT_LIMIT = 2       # ticks a rider waits for a blocked cell before proceeding

TUNABLE_PARAMS = (
    "INITIAL_FUNDS",
    "RIDER_RECRUIT_COST",
    "MAX_RIDERS",
    "DELIVERY_FEE",
    "RIDER_OPERATING_COST",
    "MIN_SPEED",
    "MAX_SPEED",
    "MAX_ACTIVE_ORDERS",
    "LOAD_PENALTY",
    "DEADLOCK_WAIT_LIMIT",
)

PARAM_MINIMUMS = {
    "INITIAL_FUNDS": -10 ** 9,
    "MIN_SPEED": 1,
    "MAX_SPEED": 1,
    "MAX_RIDERS": 1,
    "MAX_ACTIVE_ORDERS": 1,
}

CONFIG_FILE = "config.json"
DEFAULT_STATE_FILE = "state.json"


def load_config(path=CONFIG_FILE):
    """Load tunable parameter overrides from a JSON file.

    The JSON file must contain an object whose keys are parameter names from
    :data:`TUNABLE_PARAMS`. Invalid entries are logged and ignored. A missing
    file is not an error; defaults are kept.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        bool: True if the file was read and parsed, False otherwise.
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using default parameters.", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.error("Could not read configuration file %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.error("Configuration file %s must contain a JSON object.", path)
        return False

    module_globals = globals()
    for name in TUNABLE_PARAMS:
        if name not in data:
            continue
        try:
            value = int(data[name])
        except (TypeError, ValueError):
            logger.warning("Parameter %s must be an integer; ignored.", name)
            continue
        minimum = PARAM_MINIMUMS.get(name, 0)
        if value < minimum:
            logger.warning("Parameter %s must be >= %d; ignored.", name, minimum)
            continue
        module_globals[name] = value
        logger.info("Parameter %s set to %d from %s.", name, value, path)
    return True
