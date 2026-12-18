"""Configuration loading for the food delivery dispatch simulator.

Parameters are read from ``config.json`` located next to this module.
Missing or invalid entries fall back to built-in defaults.
"""

import copy
import json
import logging
import os
from typing import Any, Dict

LOGGER = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 5000,
    "recruit_cost": 1000,
    "delivery_reward": 300,
    "max_riders": 20,
    "min_riders": 0,
    "speed_choices": [10, 15, 20],
    "load_penalty": 200,
    "overload_threshold": 2,
    "max_wait_ticks": 2,
    "state_file": "simulation_state.json",
}

_INT_KEYS = (
    "initial_funds",
    "recruit_cost",
    "delivery_reward",
    "max_riders",
    "min_riders",
    "load_penalty",
    "overload_threshold",
    "max_wait_ticks",
)


def _validate(config: Dict[str, Any]) -> None:
    """Replace invalid entries in ``config`` with their default values.

    Args:
        config: Configuration dictionary to validate in place.
    """
    for key in _INT_KEYS:
        value = config[key]
        if isinstance(value, bool) or not isinstance(value, int):
            LOGGER.error("Config %r must be an integer; using default.", key)
            config[key] = DEFAULT_CONFIG[key]
    speeds = config["speed_choices"]
    if (not isinstance(speeds, list) or not speeds
            or not all(isinstance(s, int) and not isinstance(s, bool) and s > 0
                       for s in speeds)):
        LOGGER.error("Config 'speed_choices' is invalid; using default.")
        config["speed_choices"] = list(DEFAULT_CONFIG["speed_choices"])
    if not isinstance(config["state_file"], str) or not config["state_file"]:
        LOGGER.error("Config 'state_file' is invalid; using default.")
        config["state_file"] = DEFAULT_CONFIG["state_file"]


def load_config(path: str = CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A dictionary containing every configuration key.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not os.path.exists(path):
        LOGGER.info("Config file %s not found; using defaults.", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        LOGGER.error("Could not read config %s: %s; using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        LOGGER.error("Config file %s must contain a JSON object; using defaults.", path)
        return config
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            LOGGER.warning("Unknown config key %r ignored.", key)
            continue
        config[key] = value
    _validate(config)
    return config
