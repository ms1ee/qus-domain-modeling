"""Configuration loading and JSON state persistence."""

import json
import logging
import os

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 500,
    "recruit_min_funds": 300,
    "rider_speed": 10,
}

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"


def load_config(path=DEFAULT_CONFIG_PATH):
    """Load system parameters from a JSON file, falling back to defaults.

    Only keys present in DEFAULT_CONFIG with integer values are accepted.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dict of configuration parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        LOGGER.warning("Config %s must contain a JSON object", path)
        return config
    for key in DEFAULT_CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            config[key] = value
    return config


def save_state(snapshot, path=DEFAULT_STATE_PATH):
    """Write the simulation snapshot to a JSON file.

    Args:
        snapshot: JSON-serialisable dict describing system parameters,
            riders and order history.
        path: Destination file path.

    Returns:
        True if the file was written successfully, otherwise False.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, indent=2)
        return True
    except (OSError, TypeError, ValueError) as exc:
        LOGGER.error("Could not save state to %s: %s", path, exc)
        return False
