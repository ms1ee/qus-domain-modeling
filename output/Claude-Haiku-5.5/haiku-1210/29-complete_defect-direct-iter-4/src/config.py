"""System configuration defaults and JSON configuration loading.

Configuration values can be overridden by a JSON file named
``config.json`` located in the project root. Unknown keys and keys with
a mismatching type are ignored with a warning.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_speed": 100,
    "consistency_check_interval": 50,
    "log_file": "dispatch.log",
    "state_file": "dispatch_state.json",
}

CONFIG = dict(DEFAULT_CONFIG)


def load_config(path):
    """Load configuration overrides from a JSON file.

    Missing or malformed files do not abort the program; the defaults
    are kept and the problem is logged.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The active configuration dictionary (``CONFIG``).
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s, using defaults", path)
        return CONFIG
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Failed to read configuration %s: %s", path, exc)
        return CONFIG
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return CONFIG
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        expected = type(DEFAULT_CONFIG[key])
        if not isinstance(value, expected):
            logger.warning("Configuration key '%s' has wrong type", key)
            continue
        CONFIG[key] = value
    logger.info("Configuration loaded from %s", path)
    return CONFIG
