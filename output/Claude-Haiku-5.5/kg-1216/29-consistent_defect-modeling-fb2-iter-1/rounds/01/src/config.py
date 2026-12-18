"""Central configuration constants and optional JSON settings loader.

All modules read these values at runtime through ``import config`` so that
settings loaded from a JSON file (see :func:`load_settings` and
:func:`apply_settings`) take effect everywhere.
"""

import json
import logging
import os

LOGGER = logging.getLogger(__name__)

# Map geometry: 800x800 units divided into an 8x8 grid of 100x100 cells.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Economy and rider parameters (initial rider attributes from PRD 2.1).
INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500
RIDER_SPEED = 10
RIDER_START_X = 400
RIDER_START_Y = 400

# Persistence files.
DEFAULT_SETTINGS_FILE = "dispatch_config.json"
DEFAULT_SNAPSHOT_FILE = "dispatch_state.json"

_OVERRIDABLE = (
    "INITIAL_FUNDS",
    "RECRUIT_FUND_THRESHOLD",
    "RECRUIT_COST",
    "RIDER_SPEED",
    "RIDER_START_X",
    "RIDER_START_Y",
)


def load_settings(path=DEFAULT_SETTINGS_FILE):
    """Load integer system parameters from a JSON file.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: Mapping of overridable parameter names to integer values.
        An empty dict is returned when the file is missing or invalid.
    """
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        LOGGER.warning("Could not read settings file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        LOGGER.warning("Settings file %s must contain a JSON object", path)
        return {}
    settings = {}
    for name in _OVERRIDABLE:
        value = data.get(name)
        if isinstance(value, int) and not isinstance(value, bool):
            settings[name] = value
    return settings


def apply_settings(settings):
    """Apply loaded settings to the module-level configuration values.

    Args:
        settings: Dict as returned by :func:`load_settings`.
    """
    module_globals = globals()
    for name in _OVERRIDABLE:
        if name in settings:
            module_globals[name] = int(settings[name])
            LOGGER.debug("Configuration %s set to %s", name, settings[name])
