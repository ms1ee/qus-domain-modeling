"""System parameters and JSON configuration loading."""

import json
import logging
import os

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG = {
    "recruit_threshold": 300,
    "rider_cost": 300,
    "order_fee": 150,
    "rider_speed": 50,
    "save_file": "dispatch_state.json",
    "log_file": "dispatch.log",
    "log_level": "INFO",
}

_POSITIVE_INT_KEYS = ("recruit_threshold", "rider_cost", "rider_speed")
_NON_NEGATIVE_INT_KEYS = ("order_fee",)
_STRING_KEYS = ("save_file", "log_file", "log_level")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Invalid entries are ignored with a warning.

    Args:
        path: Path to the JSON configuration file, or None for defaults.

    Returns:
        A new dict with all configuration keys.
    """
    config = dict(DEFAULT_CONFIG)
    if not path or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return config
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            continue
        if key in _POSITIVE_INT_KEYS:
            valid = _is_int(value) and value > 0
        elif key in _NON_NEGATIVE_INT_KEYS:
            valid = _is_int(value) and value >= 0
        elif key in _STRING_KEYS:
            valid = isinstance(value, str) and bool(value)
        else:
            valid = False
        if valid:
            config[key] = value
        else:
            logger.warning("Ignoring invalid config value %s=%r", key, value)
    return config
