"""Static map constants and tunable simulation parameters.

The map geometry is fixed (800x800 units, 8x8 cells of 100x100 units).
Economic and behavioural parameters live in ``SETTINGS`` and can be
overridden from a JSON configuration file via :func:`load_config`.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Dict, Optional

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "dispatch_config.json"
)

DEFAULT_SETTINGS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruitment_cost": 200,
    "operational_cost_per_order": 20,
    "delivery_revenue": 60,
    "max_riders": 20,
    "max_orders_per_rider": 3,
    "load_penalty": 150,
    "base_speed": 50,
    "speed_step": 10,
    "speed_levels": 5,
    "max_wait_ticks": 2,
    "max_log_entries": 5000,
}

SETTINGS: Dict[str, int] = dict(DEFAULT_SETTINGS)


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load overrides for ``SETTINGS`` from a JSON file.

    Unknown keys, non-integer values and negative values are ignored with a
    logged warning. A missing or unreadable file keeps the defaults.

    Args:
        path: Path to the JSON configuration file. ``None`` uses the default
            path next to this module.

    Returns:
        The (possibly updated) ``SETTINGS`` dictionary.
    """
    config_path = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(config_path):
        if path:
            logger.warning("config file %s not found; using defaults", path)
        else:
            logger.info("no config file found; using default settings")
        return SETTINGS

    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read config %s (%s); using defaults", config_path, exc)
        return SETTINGS

    if not isinstance(data, dict):
        logger.error("config %s must contain a JSON object; using defaults", config_path)
        return SETTINGS

    for key, value in data.items():
        if key not in DEFAULT_SETTINGS:
            logger.warning("unknown setting %r ignored", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            logger.warning("setting %r must be a non-negative integer; ignored", key)
            continue
        SETTINGS[key] = value
    logger.info("configuration loaded from %s", config_path)
    return SETTINGS
