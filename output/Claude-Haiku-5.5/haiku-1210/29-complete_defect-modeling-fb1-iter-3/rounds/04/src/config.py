"""System configuration parameters and optional JSON configuration loading.

Fixed map geometry (800x800 units, 8x8 grid, 100-unit cells) is defined
as constants. Tunable business parameters live in ``PARAMS`` and may be
overridden from a JSON configuration file.
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

DEFAULT_PARAMS: Dict[str, int] = {
    "recruit_threshold": 300,      # funds needed to recruit a rider
    "rider_cost": 300,             # funds consumed by a new rider
    "order_fee": 0,                # funds added per accepted order (0 = none)
    "initial_funds": 0,            # starting system funds (may be negative)
    "rider_speed": 50,             # movement units per tick
    "max_orders_per_rider": 3,     # concurrent orders per rider
    "load_penalty": 100,           # assignment cost added per active order
    "deadlock_wait_limit": 3,      # ticks a rider waits before forcing a move
    "max_ticks_per_order": 2000,   # safety limit for run-to-completion
    "log_limit": 500,              # max status-event entries kept per rider
    "history_limit": 200,          # max remembered commands
}

PARAMS: Dict[str, int] = dict(DEFAULT_PARAMS)
CONFIG_PATH = "dispatch_config.json"


def load_params(path: str = CONFIG_PATH) -> Dict[str, int]:
    """Load tunable parameters from a JSON file, merging with defaults.

    Unknown keys and invalid values are ignored with a warning. A missing
    file is not an error; defaults are used.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The global ``PARAMS`` dictionary after merging.
    """
    if not os.path.exists(path):
        logger.info("Config file %s not found; using default parameters", path)
        return PARAMS
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data: Any = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config file %s: %s", path, exc)
        return PARAMS
    if not isinstance(data, dict):
        logger.warning("Config file %s must contain a JSON object", path)
        return PARAMS
    for key, value in data.items():
        if key not in DEFAULT_PARAMS:
            logger.warning("Ignoring unknown config key '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Config key '%s' must be an integer", key)
            continue
        if value < 0 and key != "initial_funds":
            logger.warning("Config key '%s' must be non-negative", key)
            continue
        PARAMS[key] = value
    return PARAMS


def save_params(path: str = CONFIG_PATH) -> None:
    """Write the current tunable parameters to a JSON file.

    Args:
        path: Destination file path.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(PARAMS, handle, indent=2)
    except OSError as exc:
        logger.error("Could not write config file %s: %s", path, exc)
