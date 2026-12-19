"""Configuration constants for the food delivery dispatch simulator.

Numeric parameters can be overridden at start-up through a JSON file
(see :func:`load_overrides`). Other modules read these values through the
``config`` module object so that overrides take effect everywhere.
"""

import json
import logging
import os
from typing import Dict

logger = logging.getLogger("dispatch.config")

# Map geometry
MAP_SIZE = 800            # Map is MAP_SIZE x MAP_SIZE units.
CELL_SIZE = 100           # Each grid cell is CELL_SIZE x CELL_SIZE units.
GRID_DIM = 8              # 8x8 grid of cells.
ROAD_STEP = 50            # Spacing of road-network nodes.
COORD_MIN = 0             # Lowest accepted user coordinate.
COORD_MAX = MAP_SIZE      # Highest accepted user coordinate.

# Economy and fleet
INITIAL_FUNDS = 1000      # Starting system funds.
RIDER_COST = 100          # Funds deducted per recruited rider.
MAX_RIDERS = 10           # Upper bound on fleet size.
RIDER_SPEED = 10          # Movement speed in units per tick (one block = 10 ticks).
DELIVERY_FEE = 30         # Funds credited per completed delivery.

# Dispatch and movement heuristics
LOAD_PENALTY = 200        # Score penalty per order already held by a rider.
BUSY_PENALTY = 50         # Score penalty for a rider that is not idle.
MAX_WAIT_TICKS = 3        # Ticks a rider waits for a blocked node before forcing through.
ARRIVAL_RADIUS = 50       # Manhattan distance at which a rider counts as "near" a location.

DEFAULT_CONFIG_FILE = "dispatch_config.json"

_OVERRIDABLE = {
    "INITIAL_FUNDS",
    "RIDER_COST",
    "MAX_RIDERS",
    "RIDER_SPEED",
    "DELIVERY_FEE",
    "LOAD_PENALTY",
    "BUSY_PENALTY",
    "MAX_WAIT_TICKS",
    "ARRIVAL_RADIUS",
}

_POSITIVE_ONLY = {"MAX_RIDERS", "RIDER_SPEED"}


def load_overrides(path: str = DEFAULT_CONFIG_FILE) -> Dict[str, int]:
    """Load optional parameter overrides from a JSON file.

    The file must contain a JSON object mapping parameter names to integers.
    Unknown or invalid entries are logged and ignored. A missing file is not
    an error; defaults are kept.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary of the overrides that were actually applied.
    """
    applied: Dict[str, int] = {}
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return applied
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Ignoring configuration file %s: %s", path, exc)
        return applied
    if not isinstance(data, dict):
        logger.warning("Configuration file %s must contain a JSON object.", path)
        return applied

    for key, value in data.items():
        if key not in _OVERRIDABLE:
            logger.warning("Unknown configuration key ignored: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Configuration key %s must be an integer.", key)
            continue
        minimum = 1 if key in _POSITIVE_ONLY else 0
        if value < minimum:
            logger.warning("Configuration key %s must be >= %d.", key, minimum)
            continue
        globals()[key] = value
        applied[key] = value
    if applied:
        logger.info("Applied configuration overrides: %s", applied)
    return applied
