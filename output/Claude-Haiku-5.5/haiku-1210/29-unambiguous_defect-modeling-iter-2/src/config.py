"""System-wide configuration constants and settings loader.

Default values follow the PRD. Selected values (initial funds, recruitment
cost, rider cap) can be overridden through a JSON configuration file.
"""

import json
import logging
import os

# Map geometry (PRD 3.4)
MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE  # 8 x 8 cells
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Economy and capacity (PRD 2.1)
INITIAL_FUNDS = 1000
RECRUITMENT_COST = 200
MAX_RIDERS = 10

# Rider parameters (PRD 2.2 / 3.2)
RIDER_SPEED_MIN = 40
RIDER_SPEED_MAX = 80  # units per tick

# Assignment scoring: each queued order adds this penalty (PRD 2.3)
LOAD_PENALTY = 150

# Files (PRD 3.1 / 6.2)
CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"

DEFAULT_SETTINGS = {
    "initial_funds": INITIAL_FUNDS,
    "recruitment_cost": RECRUITMENT_COST,
    "max_riders": MAX_RIDERS,
}

_logger = logging.getLogger("dispatch.config")


def load_settings(path=CONFIG_FILE):
    """Load system settings from a JSON file, falling back to defaults.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        dict: Mapping of setting names to integer values.
    """
    settings = dict(DEFAULT_SETTINGS)
    if not os.path.exists(path):
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        _logger.warning("Could not read config %s: %s; using defaults", path, exc)
        return settings
    if not isinstance(data, dict):
        _logger.warning("Config %s must contain a JSON object; using defaults", path)
        return settings
    for key in settings:
        if key in data:
            try:
                settings[key] = int(data[key])
            except (TypeError, ValueError):
                _logger.warning("Invalid value for '%s' in %s; using default", key, path)
    return settings
