"""Configuration constants and optional JSON configuration loading.

The constants in this module describe the fixed geometry of the simulator
(an 800x800 map split into 8x8 cells of 100 units). The DEFAULT_CONFIG
dictionary holds the tunable business parameters, which may be overridden
by a JSON configuration file passed to :func:`load_config`.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

logger = logging.getLogger("dispatch.config")

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8

# Input limits (user-facing validation range)
MAX_INPUT_COORD = 1000
MAX_TICKS_PER_COMMAND = 1000

# Rider parameters (initial attributes per PRD section 2.1).
# The spawn point is the grid cell centre of (400, 400) per the PRD
# cell-centre formula: (400 // 100) * 100 + 50 = 450.
RIDER_SPEED = 10
RIDER_START_X = 450
RIDER_START_Y = 450

# Business parameters
INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500

DEFAULT_CONFIG: dict[str, int] = {
    "initial_funds": INITIAL_FUNDS,
    "recruit_fund_threshold": RECRUIT_FUND_THRESHOLD,
    "recruit_cost": RECRUIT_COST,
    "rider_speed": RIDER_SPEED,
}


def load_config(path: Optional[str] = None) -> dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Invalid entries are reported through the logger and replaced with the
    default value, so a malformed configuration never prevents start-up.

    Args:
        path: Path to a JSON file containing a flat object whose keys are a
            subset of DEFAULT_CONFIG. ``None`` returns the defaults.

    Returns:
        A new dictionary containing every configuration key.
    """
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if not path:
        return config

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Configuration file %s not found; using defaults.", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration file %s (%s); using defaults.", path, exc)
        return config

    if not isinstance(data, dict):
        logger.warning("Configuration file %s must contain a JSON object; using defaults.", path)
        return config

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Config key '%s' must be an integer; using default %s.", key, default)
            continue
        if key == "rider_speed" and value <= 0:
            logger.warning("Config key 'rider_speed' must be positive; using default %s.", default)
            continue
        if key in ("recruit_cost", "recruit_fund_threshold") and value < 0:
            logger.warning("Config key '%s' must not be negative; using default %s.", key, default)
            continue
        config[key] = value
    return config
