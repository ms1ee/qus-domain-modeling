"""System parameters and optional JSON configuration loading.

All tunable values live in the ``SETTINGS`` dictionary. A JSON file can
override any existing key via :func:`load_config`.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# Fixed geometry of the city map (PRD 3.4).
MAP_SIZE = 800
GRID_CELL_SIZE = 100
GRID_SIZE = 8

# Rider spawn point (the depot at the top-left street intersection).
DEPOT = (0, 0)

# Tunable parameters (can be overridden by a JSON configuration file).
SETTINGS: Dict[str, Any] = {
    "recruit_threshold": 300,   # funds needed to recruit a new rider
    "recruit_cost": 300,        # funds spent when a rider is recruited
    "initial_funds": 300,       # funds available at system start-up
    "delivery_fee": 100,        # funds earned per completed delivery
    "rider_speed": 20,          # units moved per tick
    "load_penalty": 150,        # assignment penalty per already-queued order
    "state_file": "dispatch_state.json",
}


def load_config(path: Optional[str]) -> Dict[str, Any]:
    """Load parameter overrides from a JSON file into ``SETTINGS``.

    Unknown keys and values of the wrong type are ignored with a warning.
    Missing files are tolerated and the defaults are kept.

    Args:
        path: Path to a JSON file, or ``None`` to keep defaults.

    Returns:
        The (possibly updated) ``SETTINGS`` dictionary.
    """
    if not path:
        return SETTINGS
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults.", path)
        return SETTINGS
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return SETTINGS

    if not isinstance(data, dict):
        logger.error("Configuration root must be a JSON object.")
        return SETTINGS

    for key, value in data.items():
        if key not in SETTINGS:
            logger.warning("Ignoring unknown configuration key '%s'.", key)
            continue
        default = SETTINGS[key]
        if isinstance(default, bool) or not isinstance(value, type(default)):
            logger.warning("Configuration key '%s' has wrong type; ignored.", key)
            continue
        if isinstance(value, int) and value <= 0 and key not in ("initial_funds",):
            logger.warning("Configuration key '%s' must be positive; ignored.", key)
            continue
        SETTINGS[key] = value
    return SETTINGS
