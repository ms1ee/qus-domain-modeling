"""System parameters and optional JSON configuration loading."""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("dispatch.config")

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 3000,
    "recruit_cost": 200,
    "max_riders": 12,
    "rider_speed": 20,
    "order_fee": 30,
    "max_orders_per_rider": 3,
    "rider_load_penalty": 120,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters, overriding defaults with a JSON file if present.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A dictionary of system parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s. Using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s is not a JSON object. Using defaults.", path)
        return config
    for key, value in data.items():
        if key in DEFAULT_CONFIG and type(value) is type(DEFAULT_CONFIG[key]):
            config[key] = value
        else:
            logger.warning("Ignoring invalid config entry: %s", key)
    return config
