"""System-wide constants and configuration loading.

Physical constants describe the 800x800 map made of 8x8 cells of 100 units.
Runtime-tunable parameters can be overridden with a JSON configuration file.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("dispatch.config")

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
COORD_INPUT_MIN = 0
COORD_INPUT_MAX = 1000

INITIAL_FUNDS = 1000
RECRUIT_COST = 500
RECRUIT_MIN_FUNDS = 300

RIDER_SPAWN_X = 400
RIDER_SPAWN_Y = 400
# Initial rider speed (units/tick) as specified for newly created riders.
RIDER_SPEED = 10

MAX_TICKS_PER_ORDER = 10000

DEFAULT_SETTINGS: Dict[str, int] = {
    "initial_funds": INITIAL_FUNDS,
    "recruit_cost": RECRUIT_COST,
    "recruit_min_funds": RECRUIT_MIN_FUNDS,
    "rider_speed": RIDER_SPEED,
    "max_ticks_per_order": MAX_TICKS_PER_ORDER,
}


def load_settings(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system settings, optionally overriding defaults from a JSON file.

    Only keys present in :data:`DEFAULT_SETTINGS` are accepted, and their
    values must be non-boolean integers. Any problem with the file results in
    a warning and the defaults are used.

    Args:
        path: Path to a JSON configuration file, or ``None`` for defaults.

    Returns:
        A dictionary of effective settings.
    """
    settings: Dict[str, Any] = dict(DEFAULT_SETTINGS)
    if not path:
        return settings
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration %s: %s; using defaults", path, exc)
        return settings
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object; using defaults", path)
        return settings
    for key in DEFAULT_SETTINGS:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            settings[key] = value
        elif value is not None:
            logger.warning("Ignoring invalid setting %s=%r", key, value)
    return settings
