"""Configuration for the food delivery dispatch simulator.

Module-level constants describe the fixed grid geometry. The ``SETTINGS``
dictionary holds tunable parameters that may be overridden by a JSON
configuration file (``dispatch_config.json`` by default).
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

MAP_SIZE = 800          # Map is 800 x 800 units.
CELL_SIZE = 100         # Each grid cell is 100 x 100 units.
GRID_DIMENSION = 8      # 8 x 8 cells.
MIN_COORD = 0
MAX_COORD = MAP_SIZE

DEFAULT_CONFIG_PATH = "dispatch_config.json"

SETTINGS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruitment_cost": 200,
    "operating_cost_per_tick": 1,
    "order_fee": 80,
    "max_riders": 20,
    "rider_speed": 20,
    "load_penalty": 150,
}

_MINIMUMS = {"rider_speed": 1, "max_riders": 1}


def load_settings(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, int]:
    """Load parameter overrides from a JSON file.

    The file may either be a flat mapping of setting names to integers or a
    mapping with a top-level ``"settings"`` key. Unknown or invalid entries
    are logged and ignored.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A copy of the effective settings dictionary.
    """
    if not os.path.exists(path):
        return dict(SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data: Any = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return dict(SETTINGS)

    overrides = data.get("settings", data) if isinstance(data, dict) else {}
    for key, value in overrides.items():
        if key not in SETTINGS:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Configuration key '%s' must be an integer", key)
            continue
        if value < _MINIMUMS.get(key, 0):
            logger.warning("Configuration key '%s' is below its minimum", key)
            continue
        SETTINGS[key] = value
    return dict(SETTINGS)
