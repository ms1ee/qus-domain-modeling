"""Configuration parameters for the food delivery dispatch simulator.

Default values are defined in ``DEFAULTS``. They can be overridden by a JSON
configuration file loaded with :func:`load_settings`.
"""

import json
import logging

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE

DEFAULTS = {
    "start_funds": 300,          # funds available when the system starts
    "recruit_threshold": 300,    # funds needed to automatically recruit a rider
    "recruit_cost": 300,         # funds consumed by each recruitment
    "max_riders": 20,            # upper bound on simultaneously active riders
    "default_speed": 10,         # rider speed in units per tick
    "order_fee": 100,            # income credited on each completed delivery
    "load_penalty": 200,         # assignment cost added per active order of a rider
    "max_wait_ticks": 3,         # ticks a rider waits for a blocked cell before proceeding
    "history_size": 100,         # number of command-history entries kept
    "state_file": "data/state.json",  # JSON file used to persist simulator state
}

settings = dict(DEFAULTS)


def get_setting(key):
    """Return the current value of a configuration parameter.

    Args:
        key (str): Parameter name, one of the keys of ``DEFAULTS``.

    Returns:
        The current value of the parameter.
    """
    return settings[key]


def load_settings(path):
    """Load configuration overrides from a JSON file.

    Unknown keys and values of the wrong type are ignored with a warning.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        bool: True if the file was read successfully, False otherwise.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not load configuration from %s: %s", path, exc)
        return False

    if not isinstance(data, dict):
        logger.warning("Configuration file %s must contain a JSON object", path)
        return False

    for key, value in data.items():
        if key not in DEFAULTS:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        expected = type(DEFAULTS[key])
        if expected is int and isinstance(value, int) and not isinstance(value, bool):
            settings[key] = value
        elif expected is str and isinstance(value, str):
            settings[key] = value
        else:
            logger.warning("Invalid value for configuration key '%s': %r", key, value)
    return True
