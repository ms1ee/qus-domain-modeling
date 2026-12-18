"""System-wide constants and configurable parameters.

The defaults below can be overridden by a JSON configuration file that is
loaded with :func:`load_config`.
"""

import copy
import json
import logging

logger = logging.getLogger("dispatch.config")

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_min_funds": 300,
    "rider_start_x": 435,
    "rider_start_y": 385,
    "rider_speed": 10,
    "max_wait_ticks": 2,
}


def load_config(path):
    """Load system parameters from a JSON file, merged over the defaults.

    Args:
        path: Path to a JSON file containing a single object.

    Returns:
        dict: The effective configuration dictionary.

    Raises:
        ValueError: If the file content is malformed or a value is invalid.
        OSError: If the file cannot be read.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if key not in cfg:
            logger.warning("Unknown configuration key ignored: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"configuration value for '{key}' must be an integer")
        cfg[key] = value
    if cfg["rider_speed"] <= 0:
        raise ValueError("rider_speed must be a positive integer")
    if cfg["max_wait_ticks"] < 0:
        raise ValueError("max_wait_ticks must not be negative")
    return cfg
