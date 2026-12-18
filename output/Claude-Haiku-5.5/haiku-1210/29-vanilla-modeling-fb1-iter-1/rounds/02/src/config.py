"""System configuration loading.

System parameters are read from ``config.json`` located next to this module.
Missing or malformed entries fall back to the built-in defaults so that the
program always starts with a consistent configuration.
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_start_x": 435,
    "rider_start_y": 385,
    "rider_speed": 10,
    "max_ticks_per_command": 10000,
    "state_file": "simulation_state.json",
}

CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "config.json"
)


def load_config(path: str = CONFIG_FILE) -> Dict[str, Any]:
    """Load configuration values from a JSON file.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A dictionary containing every key from ``DEFAULT_CONFIG``. Values
        read from the file replace defaults only when their type matches.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return config
    for key, default in DEFAULT_CONFIG.items():
        if key in data and type(data[key]) is type(default):
            config[key] = data[key]
        elif key in data:
            logger.warning("Ignoring config key '%s' with wrong type", key)
    return config


CONFIG: Dict[str, Any] = load_config()
