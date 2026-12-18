"""Configuration parameters and JSON persistence for the dispatch simulator.

The grid geometry (800x800 map, 100x100 cells, 8x8 grid) is fixed by the PRD
and is defined here as constants. Tunable business parameters are stored in a
JSON configuration file which is created with defaults when missing.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE

DEFAULT_CONFIG_PATH = "dispatch_config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"

DEFAULT_PARAMETERS = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "rider_speed": 50,
    "delivery_fee": 100,
    "rider_payout": 60,
    "turn_penalty": 0.5,
    "occupied_penalty": 2.0,
    "max_ticks_per_order": 10000,
}


def default_config():
    """Return a fresh copy of the default parameter dictionary."""
    return dict(DEFAULT_PARAMETERS)


def save_config(path, config):
    """Write a configuration dictionary to a JSON file.

    Args:
        path: Destination file path.
        config: Dictionary of parameters to serialize.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=4, sort_keys=True)


def _is_valid_value(value, default):
    """Check that ``value`` has a numeric type compatible with ``default``."""
    if isinstance(value, bool):
        return False
    if isinstance(default, float):
        return isinstance(value, (int, float))
    return isinstance(value, int)


def load_config(path=DEFAULT_CONFIG_PATH):
    """Load system parameters from a JSON file.

    If the file does not exist it is created with default values. Invalid
    entries are ignored and the default value is kept for them.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A dictionary containing all known parameters.
    """
    config = default_config()
    if not os.path.exists(path):
        try:
            save_config(path, config)
            logger.info("Created default configuration at %s", path)
        except OSError as exc:
            logger.warning("Could not create configuration file %s: %s", path, exc)
        return config

    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s; using defaults", path, exc)
        return config

    if not isinstance(data, dict):
        logger.error("Configuration %s is not a JSON object; using defaults", path)
        return config

    for key, default in DEFAULT_PARAMETERS.items():
        if key not in data:
            continue
        if _is_valid_value(data[key], default):
            config[key] = data[key]
        else:
            logger.warning("Ignoring invalid configuration value for %s", key)
    return config
