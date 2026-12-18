"""System-wide parameters with optional JSON overrides.

Other modules access these values through ``import config as cfg`` so that
values loaded by :func:`load_config` take effect everywhere.
"""

import json
import logging
import os

LOGGER = logging.getLogger("fooddispatch.config")

# Map geometry: 800x800 units, 8x8 cells of 100 units each.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
LATTICE_STEP = 50
MIN_COORD = 0
MAX_COORD = MAP_SIZE

# Economy and fleet parameters.
INITIAL_FUNDS = 10000
RIDER_RECRUIT_COST = 500
MAX_RIDERS = 20
DEFAULT_RIDER_SPEED = 10  # units per tick
DELIVERY_FEE = 100
LOAD_PENALTY = 200

# Runtime parameters.
MAX_RIDER_LOG = 5000
DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_SNAPSHOT_PATH = "snapshot.json"

OVERRIDABLE = (
    "INITIAL_FUNDS",
    "RIDER_RECRUIT_COST",
    "MAX_RIDERS",
    "DEFAULT_RIDER_SPEED",
    "DELIVERY_FEE",
    "LOAD_PENALTY",
)


def get_parameters():
    """Return the currently effective overridable parameters.

    Returns:
        dict: Mapping of parameter name to its current integer value.
    """
    return {name: globals()[name] for name in OVERRIDABLE}


def load_config(path=DEFAULT_CONFIG_PATH):
    """Load parameter overrides from a JSON file.

    Missing or malformed files are logged and the defaults are kept.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        dict: The effective parameters after applying overrides.
    """
    if not os.path.isfile(path):
        LOGGER.info("No configuration file at %s; using defaults.", path)
        return get_parameters()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read configuration %s: %s", path, exc)
        return get_parameters()
    if not isinstance(data, dict):
        LOGGER.warning("Configuration %s must contain a JSON object.", path)
        return get_parameters()
    for name in OVERRIDABLE:
        if name not in data:
            continue
        value = data[name]
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            globals()[name] = value
        else:
            LOGGER.warning("Ignoring invalid value for %s: %r", name, value)
    return get_parameters()
