"""System parameters and optional JSON configuration loading.

Parameters can be customised by placing a ``config.json`` file next to this
module. Unknown keys are ignored and values with the wrong type fall back to
their defaults.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

LOGGER = logging.getLogger("dispatch.config")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "map_size": 800,
    "cell_size": 100,
    "max_coordinate": 800,
    "recruit_threshold": 300,
    "rider_hire_cost": 300,
    "order_fee": 100,
    "rider_payout": 20,
    "rider_speed": 50,
    "spawn_x": 400,
    "spawn_y": 400,
    "max_orders_per_rider": 3,
    "log_file": "dispatch.log",
    "state_file": "dispatch_state.json",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON configuration file. Defaults to
            ``config.json`` located next to this module.

    Returns:
        A new dictionary containing every known configuration key.
    """
    config = dict(DEFAULT_CONFIG)
    config_path = path or DEFAULT_CONFIG_PATH
    if not os.path.isfile(config_path):
        return config
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Could not read config file %s: %s", config_path, exc)
        return config
    if not isinstance(data, dict):
        LOGGER.error("Config file %s must contain a JSON object", config_path)
        return config
    for key, default in DEFAULT_CONFIG.items():
        if key in data and type(data[key]) is type(default):
            config[key] = data[key]
        elif key in data:
            LOGGER.warning("Ignoring config key %r with wrong type", key)
    return config
