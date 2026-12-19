"""System configuration defaults and optional JSON loading."""

import json
import logging
import os

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"

DEFAULT_CONFIG = {
    "initial_funds": 3000,
    "recruitment_cost": 500,
    "min_riders": 2,
    "max_riders": 12,
    "max_orders_per_rider": 3,
    "load_penalty": 200,
}


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON configuration file. Defaults to
            ``config.json`` in the current working directory.

    Returns:
        dict: A complete configuration dictionary containing every key from
        ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or CONFIG_FILE
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config '%s': %s. Using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config '%s' is not a JSON object. Using defaults.", path)
        return config
    for key in DEFAULT_CONFIG:
        if key in data:
            try:
                config[key] = int(data[key])
            except (TypeError, ValueError):
                logger.warning("Invalid value for config key '%s'; default kept.", key)
    return config
