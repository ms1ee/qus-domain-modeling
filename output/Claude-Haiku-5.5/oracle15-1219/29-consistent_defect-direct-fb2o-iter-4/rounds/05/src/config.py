"""System parameter defaults and optional JSON configuration loading."""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 500,
    "recruit_min_funds": 300,
    "rider_start_x": 450,
    "rider_start_y": 450,
    "rider_speed": 10,
    "max_input_coordinate": 1000,
    "log_level": "WARNING",
}

_POSITIVE_INT_KEYS = ("recruit_cost", "rider_speed")
_INT_KEYS = (
    "initial_funds",
    "recruit_min_funds",
    "rider_start_x",
    "rider_start_y",
    "max_input_coordinate",
)


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid values are replaced by defaults and
    a warning is logged.

    Args:
        path: Path to the JSON configuration file. ``None`` or a missing
            file yields the default configuration.

    Returns:
        A new dictionary containing all configuration keys.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults.", path)
        return config

    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key '%s'.", key)
            continue
        if key in _INT_KEYS or key in _POSITIVE_INT_KEYS:
            if isinstance(value, bool) or not isinstance(value, int):
                logger.warning("Config '%s' must be an integer; using default.", key)
                continue
            if key in _POSITIVE_INT_KEYS and value <= 0:
                logger.warning("Config '%s' must be positive; using default.", key)
                continue
        config[key] = value
    return config


def save_config(config: Dict[str, Any], path: str) -> None:
    """Write a configuration dictionary to a JSON file.

    Args:
        config: Configuration values to persist.
        path: Destination file path.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
    except OSError as exc:
        logger.error("Could not write config %s: %s", path, exc)
