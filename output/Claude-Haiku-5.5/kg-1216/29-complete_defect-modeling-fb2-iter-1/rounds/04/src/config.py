"""System configuration defaults and JSON configuration loading."""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG_PATH = "dispatch_config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "max_riders": 50,
    "rider_speed": 10,
    "load_penalty": 150,
    "max_ticks_per_order": 10000,
    "command_history_size": 100,
    "state_file": "dispatch_state.json",
    "log_file": "dispatch.log",
    "log_level": "WARNING",
}

_INT_KEYS = {
    "initial_funds",
    "recruit_threshold",
    "recruit_cost",
    "delivery_fee",
    "max_riders",
    "rider_speed",
    "load_penalty",
    "max_ticks_per_order",
    "command_history_size",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid values are replaced by defaults and
    a warning is logged, so a broken configuration never stops the system.

    Args:
        path: Path to the JSON configuration file. Defaults to
            ``dispatch_config.json`` in the working directory.

    Returns:
        A new dictionary containing all configuration parameters.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    path = path or DEFAULT_CONFIG_PATH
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
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key '%s'", key)
            continue
        if key in _INT_KEYS:
            try:
                value = int(value)
            except (TypeError, ValueError):
                logger.warning("Invalid value for '%s'; using default", key)
                continue
            if value < 0:
                logger.warning("Negative value for '%s'; using default", key)
                continue
        config[key] = value
    if config["rider_speed"] <= 0:
        config["rider_speed"] = DEFAULT_CONFIG["rider_speed"]
    return config
