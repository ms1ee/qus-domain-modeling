"""Static map geometry and configurable simulation parameters.

The map geometry is fixed by the PRD: an 800x800 coordinate system divided
into an 8x8 grid of 100x100 cells. Economic and operational parameters can be
customised through an optional JSON configuration file.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("dispatch")

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
MIN_COORD = 0
MAX_COORD = MAP_SIZE

DEFAULT_CONFIG_FILE = "config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruitment_cost": 100,
    "rider_speed": 10,
    "min_riders": 2,
    "max_riders": 20,
    "state_file": "dispatch_state.json",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON configuration file. Defaults to
            ``config.json`` in the current working directory.

    Returns:
        A dictionary containing every key of ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or DEFAULT_CONFIG_FILE
    if not os.path.isfile(path):
        logger.info("Configuration file '%s' not found; using defaults.", path)
        return config

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Cannot read configuration file '%s': %s", path, exc)
        return config

    if not isinstance(data, dict):
        logger.warning("Configuration file '%s' must contain a JSON object.", path)
        return config

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(default, int) and not isinstance(default, bool):
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                config[key] = value
            else:
                logger.warning("Ignoring invalid value for '%s': %r", key, value)
        elif isinstance(value, type(default)):
            config[key] = value
        else:
            logger.warning("Ignoring invalid value for '%s': %r", key, value)
    return config
