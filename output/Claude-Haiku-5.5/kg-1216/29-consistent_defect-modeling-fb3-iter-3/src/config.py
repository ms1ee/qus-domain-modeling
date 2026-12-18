"""System configuration constants and optional JSON settings loader.

Only the tunable simulation parameters listed in ``SETTINGS`` may be
overridden from a JSON configuration file. The map geometry (800x800 units,
100-unit cells, 8x8 grid) is fixed by the PRD.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "dispatch_config.json"

SETTINGS = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "spawn_x": 400,
    "spawn_y": 400,
    "coord_min": 0,
    "coord_max": 800,
    "max_ticks_per_command": 1000,
}


def get(key):
    """Return a configuration value.

    Args:
        key (str): Name of the setting.

    Returns:
        The configured value.

    Raises:
        KeyError: If the setting does not exist.
    """
    return SETTINGS[key]


def load_settings(path=DEFAULT_CONFIG_PATH):
    """Load tunable settings from a JSON file if it exists.

    Unknown keys and values of the wrong type are ignored with a warning.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        bool: True if the file was read and applied, False otherwise.
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return False
    for key, value in data.items():
        if key not in SETTINGS:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Ignoring non-integer value for '%s'", key)
            continue
        SETTINGS[key] = value
    logger.info("Configuration loaded from %s", path)
    return True
