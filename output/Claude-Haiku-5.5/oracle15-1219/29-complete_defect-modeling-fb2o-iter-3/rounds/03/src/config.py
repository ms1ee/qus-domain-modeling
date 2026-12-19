"""System configuration defaults and optional JSON loading."""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "hire_threshold": 300,
    "hire_cost": 300,
    "max_riders": 20,
    "rider_speed": 10,
    "delivery_fee": 100,
    "ticks_per_command": 1,
    "data_file": "data/state.json",
}

DEFAULT_CONFIG_PATH = "config.json"


def load_config(path=None):
    """Load system parameters, falling back to defaults.

    Args:
        path: Optional path to a JSON file containing a dictionary of
            parameters. If omitted, ``config.json`` in the working
            directory is used when it exists.

    Returns:
        A new dictionary containing every parameter in DEFAULT_CONFIG,
        overridden by valid values from the JSON file.
    """
    config = dict(DEFAULT_CONFIG)
    target = path or DEFAULT_CONFIG_PATH
    if not os.path.isfile(target):
        if path:
            logger.warning("Config file %s not found; using defaults.", path)
        return config
    try:
        with open(target, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config file %s: %s", target, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Config file %s must contain a JSON object.", target)
        return config
    for key, value in data.items():
        default = DEFAULT_CONFIG.get(key)
        if default is None:
            logger.warning("Ignoring unknown config key %r", key)
            continue
        if isinstance(value, type(default)) and not isinstance(value, bool):
            config[key] = value
        else:
            logger.warning("Ignoring config key %r with invalid type", key)
    return config
