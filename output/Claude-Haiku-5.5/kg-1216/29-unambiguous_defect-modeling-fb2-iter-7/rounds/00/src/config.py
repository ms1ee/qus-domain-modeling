"""System configuration constants and JSON settings handling.

Geometry constants describe the 800x800 coordinate space divided into an
8x8 grid of 100x100 cells. Runtime tunables (funds, recruitment cost, and
similar values) can be overridden with a JSON configuration file.
"""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
COORD_MIN = 0
COORD_MAX = MAP_SIZE
MAP_STEP = 50

DEFAULT_SETTINGS = {
    "initial_funds": 5000,
    "recruitment_cost": 500,
    "max_riders": 12,
    "delivery_fee": 120,
    "base_rider_speed": 40,
    "load_penalty": 50,
    "state_file": "dispatch_state.json",
}


def load_settings(path=None):
    """Load system settings, merging a JSON file over the defaults.

    Unknown keys are ignored. Numeric settings are coerced to integers and
    invalid entries fall back to their default values.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A new dictionary containing the effective settings.
    """
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    if not path:
        return settings
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Failed to read configuration %s: %s", path, exc)
        return settings
    if not isinstance(data, dict):
        logger.error("Configuration file %s must contain a JSON object", path)
        return settings
    for key, default in DEFAULT_SETTINGS.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(default, int) and not isinstance(default, bool):
            try:
                settings[key] = int(value)
            except (TypeError, ValueError):
                logger.error("Invalid value for %s: %r", key, value)
        else:
            settings[key] = value
    return settings


def save_json(path, data):
    """Write a dictionary to a JSON file.

    Args:
        path: Destination file path.
        data: JSON-serialisable dictionary.

    Returns:
        True when the file was written successfully, otherwise False.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
        return False
