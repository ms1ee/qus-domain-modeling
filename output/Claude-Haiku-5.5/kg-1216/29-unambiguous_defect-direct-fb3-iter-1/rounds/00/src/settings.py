"""Configuration constants for the food delivery dispatch simulator.

Modules reference these values as ``settings.NAME`` at run time, so a
configuration file loaded through :func:`load_settings` takes effect everywhere.
"""

import json
import os

# Map geometry (fixed by the PRD: 800x800 units, 8x8 cells of 100x100 units).
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
INTERSECTION_STEP = CELL_SIZE

# Economic and dispatch parameters (overridable through the config file).
INITIAL_FUNDS = 10000
RECRUIT_COST = 500
MAX_RIDERS = 20
DELIVERY_FEE = 50
RIDER_SPEEDS = (20, 25, 30)
LOAD_PENALTY = 100
OCCUPIED_PENALTY = 2

# File locations and interface limits.
CONFIG_FILE = "dispatch_config.json"
SAVE_FILE = "dispatch_state.json"
HISTORY_SIZE = 100
MAX_TICKS_PER_COMMAND = 10000

OVERRIDABLE_INT_KEYS = (
    "INITIAL_FUNDS",
    "RECRUIT_COST",
    "MAX_RIDERS",
    "DELIVERY_FEE",
    "LOAD_PENALTY",
    "OCCUPIED_PENALTY",
)


def load_settings(path=None):
    """Load overridable parameters from a JSON configuration file.

    Unknown keys (for example the state section written by the persistence
    module) are ignored. Geometry constants are not overridable.

    Args:
        path: path to the JSON file. Defaults to ``CONFIG_FILE``.

    Returns:
        dict: the parameters that were applied.

    Raises:
        ValueError: if the file is malformed or a value is invalid.
    """
    path = path or CONFIG_FILE
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("invalid configuration file %s: %s" % (path, exc)) from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file %s must contain a JSON object" % path)

    applied = {}
    module_globals = globals()
    for key in OVERRIDABLE_INT_KEYS:
        if key not in data:
            continue
        value = data[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError("%s must be a non-negative integer" % key)
        module_globals[key] = value
        applied[key] = value

    if "RIDER_SPEEDS" in data:
        speeds = data["RIDER_SPEEDS"]
        if (
            not isinstance(speeds, list)
            or not speeds
            or not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in speeds)
        ):
            raise ValueError("RIDER_SPEEDS must be a non-empty list of positive integers")
        module_globals["RIDER_SPEEDS"] = tuple(speeds)
        applied["RIDER_SPEEDS"] = list(speeds)
    return applied
