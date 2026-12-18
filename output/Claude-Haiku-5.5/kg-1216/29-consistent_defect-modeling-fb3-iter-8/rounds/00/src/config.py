"""Static system parameters and JSON persistence helpers.

The constants below mirror the values defined in the PRD.  The business
parameters listed in ``DEFAULT_PARAMS`` (initial funds, recruitment cost and
recruitment funding threshold) can be overridden through a JSON configuration
file.
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

# Map geometry (800x800 units, 100x100 cells, 8x8 grid).
MAP_SIZE: int = 800
CELL_SIZE: int = 100
GRID_ROWS: int = MAP_SIZE // CELL_SIZE
GRID_COLUMNS: int = MAP_SIZE // CELL_SIZE

# Accepted user input range for coordinates.
COORD_INPUT_MIN: int = 0
COORD_INPUT_MAX: int = 1000

# Rider physical parameters.
RIDER_SPEED: int = 20
RIDER_SPAWN_X: int = 400
RIDER_SPAWN_Y: int = 400

# Default business parameters (overridable via the JSON configuration file).
DEFAULT_PARAMS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_cost": 500,
    "recruit_min_funds": 300,
}

DEFAULT_CONFIG_PATH: str = "dispatch_config.json"
DEFAULT_STATE_PATH: str = "dispatch_state.json"


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    The file may either be a flat object or contain a ``"parameters"`` object.
    Missing files, unreadable files and invalid values never abort start-up;
    they are logged and the default value is used instead.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A dictionary containing every key of ``DEFAULT_PARAMS``.
    """
    params: Dict[str, int] = dict(DEFAULT_PARAMS)
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults.", path)
        return params

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return params

    section: Any = data.get("parameters", data) if isinstance(data, dict) else {}
    if not isinstance(section, dict):
        logger.warning("Configuration %s has an invalid structure.", path)
        return params

    for key in DEFAULT_PARAMS:
        value = section.get(key)
        if value is None:
            continue
        if isinstance(value, int) and not isinstance(value, bool):
            params[key] = value
        else:
            logger.warning("Ignoring non-integer configuration value %s=%r", key, value)
    return params


def save_json(path: str, data: Dict[str, Any]) -> bool:
    """Write ``data`` to ``path`` as formatted JSON.

    Args:
        path: Destination file path.
        data: JSON-serialisable dictionary.

    Returns:
        ``True`` if the file was written successfully, ``False`` otherwise.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Failed to save %s: %s", path, exc)
        return False
    logger.info("Saved state to %s", path)
    return True
