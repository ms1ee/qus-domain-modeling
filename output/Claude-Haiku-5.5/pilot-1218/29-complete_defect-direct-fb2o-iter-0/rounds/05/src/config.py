"""System-wide constants and configurable parameters.

The map geometry constants are fixed by the PRD. The economic and behavioural
parameters can be overridden from a JSON configuration file through
:func:`load_parameters`.
"""

import json
import logging
import sys

logger = logging.getLogger(__name__)

# Map geometry (fixed): 800x800 units, 8x8 grid of 100x100 cells.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

# Economic parameters.
INITIAL_FUNDS = 300
HIRE_THRESHOLD = 300
HIRE_COST = 300
DELIVERY_FEE = 150

# Behavioural parameters.
# Default rider speed in units per tick: one grid cell (100 units) per tick.
DEFAULT_SPEED = 100
LOAD_PENALTY = 100
MAX_WAIT_TICKS = 2
MAX_AUTO_TICKS = 10000

# Persistence.
DEFAULT_STATE_FILE = "dispatch_state.json"

_CONFIGURABLE = (
    "INITIAL_FUNDS",
    "HIRE_THRESHOLD",
    "HIRE_COST",
    "DELIVERY_FEE",
    "DEFAULT_SPEED",
    "LOAD_PENALTY",
    "MAX_WAIT_TICKS",
    "MAX_AUTO_TICKS",
)


def load_parameters(path):
    """Load overridable system parameters from a JSON file.

    The JSON document must be an object whose keys are the lowercase names of
    the configurable parameters, for example ``{"delivery_fee": 200}``.
    Unknown keys are ignored with a warning.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        dict: Mapping of applied parameter names (uppercase) to values.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value has an invalid type.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration file must contain a JSON object.")

    module = sys.modules[__name__]
    applied = {}
    for key, value in data.items():
        name = str(key).upper()
        if name not in _CONFIGURABLE:
            logger.warning("Ignoring unknown configuration key '%s'.", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Configuration value for '{key}' must be an integer.")
        if name == "DEFAULT_SPEED" and value <= 0:
            raise ValueError("default_speed must be a positive integer.")
        if name in ("MAX_WAIT_TICKS", "MAX_AUTO_TICKS") and value < 0:
            raise ValueError(f"{key} must not be negative.")
        setattr(module, name, value)
        applied[name] = value
    logger.info("Loaded configuration parameters: %s", applied)
    return applied
