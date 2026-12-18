"""Configuration loading for the food delivery dispatch simulator.

System parameters can be customised with a JSON file. The file path is taken
from the ``DISPATCH_CONFIG`` environment variable, falling back to
``dispatch_config.json`` in the current working directory. Missing or invalid
files silently fall back to the defaults (a warning is logged).
"""

from __future__ import annotations

import copy
import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG: Dict[str, Any] = {
    # Funds gained for every created order.
    "order_fee": 100,
    # Funds required before a new rider is recruited.
    "recruit_threshold": 300,
    # Funds deducted when a rider is recruited.
    "recruit_cost": 300,
    # Rider movement speed in units per tick.
    "rider_speed": 10,
    # File used to persist system state on exit.
    "state_file": "dispatch_state.json",
}


def default_config_path() -> str:
    """Return the configuration file path to use.

    Returns:
        Value of the ``DISPATCH_CONFIG`` environment variable if set,
        otherwise ``dispatch_config.json`` in the current directory.
    """
    return os.environ.get("DISPATCH_CONFIG", "dispatch_config.json")


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters, merging a JSON file over the defaults.

    Args:
        path: Optional explicit path to a JSON configuration file.

    Returns:
        A new dictionary containing all known configuration keys.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    config_path = path or default_config_path()
    if not os.path.exists(config_path):
        return config
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", config_path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", config_path)
        return config
    for key, value in data.items():
        if key in config:
            config[key] = value
        else:
            logger.warning("Ignoring unknown config key '%s'", key)
    return config
