"""Configuration defaults and JSON configuration file loading."""

import json
import logging

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "max_ticks_per_order": 10000,
}


def load_config(path):
    """Load system parameters from a JSON file, falling back to defaults.

    Missing files, unreadable files, and malformed JSON all result in the
    default configuration being returned. Only known integer keys are used.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary containing every configuration key.
    """
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("Config file %s not found; using defaults.", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config file %s: %s", path, exc)
        return config

    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
            elif key in data:
                logger.warning("Ignoring invalid config value for %s", key)
    return config
