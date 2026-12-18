"""Configuration constants and helpers for the food delivery dispatch simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Streets are the grid lines where ``x`` or ``y`` is a multiple of 100.
Order locations (restaurants and customers) are snapped to street
intersections, i.e. points where both coordinates are multiples of 100.
Riders travel on streets: points where exactly one coordinate lies on a grid
line and the map boundary is not touched.

Selected parameters may be overridden with a JSON file (see ``load_config``).
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Map and grid parameters (fixed by the PRD)
# ---------------------------------------------------------------------------
MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8

# ---------------------------------------------------------------------------
# Simulation parameters (overridable through the JSON configuration file)
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 5000
RECRUITMENT_COST = 500
MAX_RIDERS = 20
DEFAULT_RIDER_SPEED = 10
LOAD_PENALTY = 400
MAX_ORDERS_PER_RIDER = 5

# ---------------------------------------------------------------------------
# Files and logging
# ---------------------------------------------------------------------------
CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"
LOG_LEVEL = "INFO"

# Road starting points where riders are recruited. Each point lies on an
# interior street (one coordinate is a multiple of 100, the other is strictly
# inside the map and not a multiple of 100), so it is neither a
# restaurant/customer location nor on the map boundary.
SPAWN_POINTS = (
    (100, 150),
    (300, 250),
    (500, 350),
    (700, 450),
    (150, 500),
    (250, 600),
    (350, 700),
    (450, 200),
)

_OVERRIDABLE = {
    "INITIAL_FUNDS",
    "RECRUITMENT_COST",
    "MAX_RIDERS",
    "DEFAULT_RIDER_SPEED",
    "LOAD_PENALTY",
    "MAX_ORDERS_PER_RIDER",
    "LOG_FILE",
    "LOG_LEVEL",
}


def load_config(path=CONFIG_FILE):
    """Load overridable parameters from a JSON file.

    Unknown keys and keys with a type mismatch are ignored with a warning.
    A missing or malformed file leaves the defaults untouched.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        dict: The parameters that were actually applied.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Configuration file %s must contain a JSON object.", path)
        return {}

    applied = {}
    module_globals = globals()
    for key in _OVERRIDABLE:
        if key not in data:
            continue
        value = data[key]
        default = module_globals[key]
        if type(value) is not type(default):
            logger.warning("Ignoring config key %s: wrong type.", key)
            continue
        module_globals[key] = value
        applied[key] = value
    return applied


def validate_coordinate(value):
    """Check that a coordinate is an integer within the map bounds.

    Args:
        value: The coordinate to validate.

    Returns:
        int: The validated coordinate.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-MAP_SIZE.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def snap_coordinate(value):
    """Snap a coordinate to the nearest street intersection (multiple of 100).

    Values outside the map are clamped to the map bounds first.

    Args:
        value (int): Coordinate in the range 0-MAP_SIZE.

    Returns:
        int: Snapped coordinate.

    Raises:
        TypeError: If the value is not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate {value!r} is not an integer")
    clamped = min(max(value, 0), MAP_SIZE)
    return ((clamped + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
