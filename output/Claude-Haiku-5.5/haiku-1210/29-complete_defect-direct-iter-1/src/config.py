"""System parameters and JSON configuration loading.

All tunable parameters live in :data:`SETTINGS`. Values may be overridden by
a JSON configuration file (``data/config.json`` by default). The file may
either be a flat object of parameters or contain them under a ``"settings"``
key. Unknown or invalid entries are ignored with a logged warning.
"""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.abspath(os.path.join(BASE_DIR, os.pardir))
DATA_DIR = os.path.join(PROJECT_DIR, "data")
LOG_DIR = os.path.join(PROJECT_DIR, "logs")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
STATE_FILE = os.path.join(DATA_DIR, "state.json")
LOG_FILE = os.path.join(LOG_DIR, "simulator.log")

DEFAULT_SETTINGS = {
    "map_size": 800,            # coordinate range is 0..map_size
    "grid_size": 8,             # 8x8 grid cells
    "cell_size": 100,           # each cell is 100x100 units
    "initial_funds": 300,       # funds at system start
    "recruit_threshold": 300,   # funds needed to trigger recruitment
    "hire_cost": 300,           # funds consumed by hiring one rider
    "delivery_fee": 100,        # funds earned per completed delivery
    "rider_speed": 100,         # units per tick (100 = one cell per tick)
    "rider_spawn": [50, 50],    # spawn position of new riders
    "load_penalty": 150,        # assignment score penalty per active order
    "deadlock_wait_limit": 3,   # ticks a rider waits before forcing progress
    "max_ticks_per_order": 2000,  # safety limit for the 'start' command
}

SETTINGS = copy.deepcopy(DEFAULT_SETTINGS)

_NON_NEGATIVE_KEYS = {
    "initial_funds",
    "load_penalty",
    "deadlock_wait_limit",
    "delivery_fee",
}
_POSITIVE_KEYS = {
    "map_size",
    "grid_size",
    "cell_size",
    "recruit_threshold",
    "hire_cost",
    "rider_speed",
    "max_ticks_per_order",
}


def _validate_value(key, value):
    """Return the validated value for ``key`` or raise ``ValueError``.

    Args:
        key: Setting name.
        value: Raw value loaded from the configuration file.

    Returns:
        The validated value (converted to the expected type).

    Raises:
        ValueError: If the value has the wrong type or range.
    """
    if key == "rider_spawn":
        if (not isinstance(value, (list, tuple)) or len(value) != 2
                or any(isinstance(v, bool) or not isinstance(v, int) for v in value)):
            raise ValueError("rider_spawn must be a list of two integers")
        return [int(value[0]), int(value[1])]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    if key in _POSITIVE_KEYS and value <= 0:
        raise ValueError(f"{key} must be positive")
    if key in _NON_NEGATIVE_KEYS and value < 0:
        raise ValueError(f"{key} must not be negative")
    return value


def _check_geometry():
    """Ensure map_size equals grid_size * cell_size, reverting if not."""
    if SETTINGS["grid_size"] * SETTINGS["cell_size"] != SETTINGS["map_size"]:
        logger.warning("Inconsistent map geometry; reverting map settings to defaults.")
        for key in ("map_size", "grid_size", "cell_size"):
            SETTINGS[key] = DEFAULT_SETTINGS[key]


def load_config(path=CONFIG_FILE):
    """Load system parameters from a JSON file into :data:`SETTINGS`.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A copy of the effective settings dictionary.
    """
    if not os.path.isfile(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return dict(SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return dict(SETTINGS)
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object.", path)
        return dict(SETTINGS)

    params = data.get("settings", data)
    if not isinstance(params, dict):
        params = {}
    for key, value in params.items():
        if key not in DEFAULT_SETTINGS:
            logger.warning("Ignoring unknown configuration key '%s'.", key)
            continue
        try:
            SETTINGS[key] = _validate_value(key, value)
        except ValueError as exc:
            logger.warning("Ignoring invalid configuration value: %s", exc)
    _check_geometry()
    logger.info("Configuration loaded from %s.", path)
    return dict(SETTINGS)
