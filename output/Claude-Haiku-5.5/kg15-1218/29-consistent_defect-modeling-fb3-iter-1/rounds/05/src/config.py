"""System configuration parameters with optional JSON overrides.

The module exposes a mutable ``CONFIG`` dictionary holding every tunable
system parameter. ``load_config`` merges values from a JSON file into it.
"""

import json
import logging
from typing import Optional

logger = logging.getLogger("dispatch.config")

CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "spawn_x": 400,
    "spawn_y": 400,
    "map_size": 800,
    "cell_size": 100,
    "grid_size": 8,
    "max_ticks": 1000,
    "coord_min": 0,
    "coord_max": 1000,
}


def load_config(path: Optional[str] = None) -> dict:
    """Load integer parameter overrides from a JSON file.

    Unknown keys, non-integer values and unreadable files are logged and
    ignored so that the defaults remain in effect.

    Args:
        path: Path to a JSON file containing a flat object. ``None`` keeps
            the defaults.

    Returns:
        The (shared) ``CONFIG`` dictionary after applying overrides.
    """
    if not path:
        return CONFIG
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Config file not found: %s; using defaults", path)
        return CONFIG
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read config file %s: %s", path, exc)
        return CONFIG

    if not isinstance(data, dict):
        logger.error("Config file %s must contain a JSON object", path)
        return CONFIG

    for key, value in data.items():
        if key not in CONFIG:
            logger.warning("Ignoring unknown config key: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Config key %s must be an integer", key)
            continue
        CONFIG[key] = value
    return CONFIG
