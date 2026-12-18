"""Configuration loading for the food delivery dispatch simulator.

System parameters are read from an optional JSON file. Any missing or
invalid value falls back to the built-in default, so the program can always
start even when the configuration file is absent or malformed.
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

CONFIG_FILE_NAME = "dispatch_config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 5000,
    "recruitment_cost": 500,
    "max_riders": 20,
    "initial_riders": 2,
    "rider_speed": 50,
    "random_seed": None,
    "log_level": "WARNING",
}

_POSITIVE_INT_KEYS = ("recruitment_cost", "max_riders", "rider_speed")
_NON_NEGATIVE_INT_KEYS = ("initial_riders",)


def load_config(path: str = CONFIG_FILE_NAME) -> Dict[str, Any]:
    """Load system parameters from a JSON file, merged with the defaults.

    Args:
        path: Path to the JSON configuration file. A missing file is not an
            error; the defaults are returned.

    Returns:
        A new dictionary containing every known configuration key.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config file %s: %s", path, exc)
        return config

    if not isinstance(data, dict):
        logger.warning("Config file %s must contain a JSON object", path)
        return config

    for key, value in data.items():
        if key in DEFAULT_CONFIG:
            config[key] = value
        else:
            logger.warning("Ignoring unknown config key '%s'", key)

    _validate(config)
    return config


def _validate(config: Dict[str, Any]) -> None:
    """Replace invalid numeric configuration values with defaults.

    Args:
        config: Configuration dictionary modified in place.
    """
    for key in _POSITIVE_INT_KEYS:
        value = config.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            logger.warning("Invalid value for '%s'; using default", key)
            config[key] = DEFAULT_CONFIG[key]

    for key in _NON_NEGATIVE_INT_KEYS:
        value = config.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            logger.warning("Invalid value for '%s'; using default", key)
            config[key] = DEFAULT_CONFIG[key]

    initial_funds = config.get("initial_funds")
    if not isinstance(initial_funds, int) or isinstance(initial_funds, bool):
        logger.warning("Invalid value for 'initial_funds'; using default")
        config["initial_funds"] = DEFAULT_CONFIG["initial_funds"]
