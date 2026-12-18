"""Shared constants and configuration loading for the dispatch simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of
100x100 cells. Cell centres (x % 100 == 50 and y % 100 == 50) are the
restaurant and customer locations; every other lattice point with a
multiple of 100 on either axis is a street.
"""

import json
import logging

LOGGER = logging.getLogger(__name__)

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
HALF_CELL = CELL_SIZE // 2
LATTICE_STEP = HALF_CELL
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Rider states (enum 0-2)
RIDER_STATE_IDLE = 0
RIDER_STATE_PICKING_UP = 1
RIDER_STATE_DELIVERING = 2
RIDER_STATE_NAMES = {
    RIDER_STATE_IDLE: "idle",
    RIDER_STATE_PICKING_UP: "picking up",
    RIDER_STATE_DELIVERING: "delivering",
}

# Movement and dispatch tuning
SPEED_CHOICES = (50, 75, 100)
MAX_WAIT_TICKS = 3
MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 300
MAX_LOG_ENTRIES = 5000
MAX_ADVANCE_TICKS = 1000

DEFAULT_SETTINGS = {
    "initial_funds": 5000,
    "recruitment_cost": 500,
    "max_riders": 12,
    "delivery_fee": 60,
    "state_file": "dispatch_state.json",
}

_INT_SETTINGS = ("initial_funds", "recruitment_cost", "max_riders", "delivery_fee")


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON object containing setting overrides.

    Returns:
        dict: A complete settings dictionary.
    """
    settings = dict(DEFAULT_SETTINGS)
    if not path:
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read config %s (%s); using defaults.", path, exc)
        return settings
    if not isinstance(data, dict):
        LOGGER.warning("Config %s must contain a JSON object; using defaults.", path)
        return settings
    for key in DEFAULT_SETTINGS:
        if key not in data:
            continue
        if key in _INT_SETTINGS:
            try:
                settings[key] = int(data[key])
            except (TypeError, ValueError):
                LOGGER.warning("Invalid integer for config key %s; keeping default.", key)
        else:
            settings[key] = data[key]
    return settings
