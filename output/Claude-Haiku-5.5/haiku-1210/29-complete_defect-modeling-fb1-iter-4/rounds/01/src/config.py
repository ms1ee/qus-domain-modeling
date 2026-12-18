"""System-wide constants and configurable simulation parameters.

Geometry constants describe the 800x800 map divided into an 8x8 grid of
100x100 cells. Tunable economic and movement parameters live in
``DEFAULT_CONFIG`` and may be overridden by a JSON configuration file.
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE
COORD_MIN = 0
COORD_MAX = MAP_SIZE

DEFAULT_RIDER_SPEED = 50
MAX_WAIT_TICKS = 3
LOAD_PENALTY = 200

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 0,
    "hire_threshold": 300,
    "hire_cost": 300,
    "order_fee": 150,
    "rider_wage_per_tick": 1,
    "rider_speed": DEFAULT_RIDER_SPEED,
}


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON file, merged over the defaults.

    Missing files are not an error; the defaults are returned and a warning
    is logged. Unknown keys are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A new dictionary containing all configuration parameters.

    Raises:
        ValueError: If the file content is malformed or a value is invalid.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        logger.warning("Config file '%s' not found; using defaults.", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read config file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Config file must contain a JSON object.")
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key '%s'.", key)
            continue
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"Config value for '{key}' must be an integer.")
        config[key] = value
    if config["rider_speed"] <= 0:
        raise ValueError("rider_speed must be a positive integer.")
    return config
