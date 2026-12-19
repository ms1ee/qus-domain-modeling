"""System-wide configuration constants for the food delivery dispatch simulator.

All numeric parameters live here so they can be tuned in one place. Selected
values can be overridden at startup from a JSON configuration file through
:func:`load_config_file`. Other modules access these values as attributes of
this module (``config.CELL_SIZE``) so that overrides take effect everywhere.
"""

import json
import logging

logger = logging.getLogger("dispatch.config")

# Map geometry: an 800x800 coordinate system split into 8x8 cells of 100 units.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE

# Accepted range for user-entered coordinates (validation range from the PRD).
COORD_INPUT_MIN = 0
COORD_INPUT_MAX = 1000

# Funds and rider economics.
INITIAL_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500

# Rider defaults.
# The spawn point is the center of the cell whose top-left corner is (400, 400).
# It is not an integer-hundred point, so it is not a restaurant/customer location.
RIDER_START_X = 450
RIDER_START_Y = 450
RIDER_SPEED = 10  # units per tick (initial rider attribute)

# Display: 16 cell steps plus the closing boundary line -> 17 characters.
# Each character represents 50 map units.
MAP_DISPLAY_SIZE = 2 * GRID_CELLS + 1

# Simulation and memory bounds (keep long-running sessions bounded in memory).
MAX_SIMULATION_TICKS = 10000
LOG_LIMIT = 5000
TRAIL_LIMIT = 2000
HISTORY_LIMIT = 100

# Files.
STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"

_OVERRIDABLE = (
    "MAP_SIZE",
    "CELL_SIZE",
    "INITIAL_FUNDS",
    "RECRUIT_MIN_FUNDS",
    "RECRUIT_COST",
    "RIDER_START_X",
    "RIDER_START_Y",
    "RIDER_SPEED",
    "MAX_SIMULATION_TICKS",
    "LOG_LIMIT",
    "TRAIL_LIMIT",
    "HISTORY_LIMIT",
)


def load_config_file(path: str) -> bool:
    """Load parameter overrides from a JSON file.

    Only integer parameters listed in ``_OVERRIDABLE`` are accepted. Unknown
    keys and invalid values are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read successfully, False otherwise.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("No configuration file found at %s; using defaults.", path)
        return False
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Failed to read configuration file %s: %s", path, exc)
        return False

    if not isinstance(data, dict):
        logger.error("Configuration file %s must contain a JSON object.", path)
        return False

    for key, value in data.items():
        if key not in _OVERRIDABLE:
            logger.warning("Ignoring unknown configuration key: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Ignoring non-integer value for %s: %r", key, value)
            continue
        globals()[key] = value
    logger.info("Configuration loaded from %s", path)
    return True
