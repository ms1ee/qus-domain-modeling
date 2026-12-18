"""Configuration constants for the food delivery dispatch simulator.

Geometric constants are fixed by the PRD. Tunable business parameters live in
``SETTINGS`` and may be overridden from a JSON configuration file through
:func:`load_settings`.
"""

import json
import logging
import os

logger = logging.getLogger("dispatch.config")

# Fixed geometry (PRD 3.4)
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = 50
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Rider starting position (origin of the map) and default speed
DEFAULT_RIDER_X = 0
DEFAULT_RIDER_Y = 0
DEFAULT_RIDER_SPEED = 1

# Tunable parameters
DEFAULT_SETTINGS = {
    "initial_funds": 300,
    "rider_hire_threshold": 300,
    "rider_hire_cost": 300,
    "delivery_fee": 120,
    "rider_speed": DEFAULT_RIDER_SPEED,
    "load_penalty": 100,
    "max_ticks_per_order": 20000,
}

SETTINGS = dict(DEFAULT_SETTINGS)

DEFAULT_CONFIG_PATH = "config.json"


def load_settings(path: str = DEFAULT_CONFIG_PATH) -> dict:
    """Load tunable settings from a JSON file, overriding the defaults.

    The file may either be a flat mapping of setting names to integers or a
    mapping with a ``"settings"`` key containing such a mapping. Unknown or
    invalid entries are ignored with a warning. A missing file is not an error.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        The active settings dictionary (the shared ``SETTINGS`` object).
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return SETTINGS
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return SETTINGS

    overrides = data.get("settings", data) if isinstance(data, dict) else {}
    for key, value in overrides.items():
        if key not in DEFAULT_SETTINGS:
            logger.warning("Ignoring unknown setting %r", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Ignoring non-integer value for setting %r", key)
            continue
        SETTINGS[key] = value
    logger.info("Configuration loaded from %s", path)
    return SETTINGS
