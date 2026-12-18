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

# Rider parameters (initial attributes per PRD section 2.1)
RIDER_SPEED = 10
RIDER_START_X = 400
RIDER_START_Y = 400

# Business parameters
INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500

DEFAULT_CONFIG: dict[str, int] = {
    "initial_funds": INITIAL_FUNDS,
    "recruit_fund_threshold": RECRUIT_FUND_THRESHOLD,
    "recruit_cost": RECRUIT_COST,
    "rider_speed": RIDER_SPEED,
    "rider_start_x": RIDER_START_X,
    "rider_start_y": RIDER_START_Y,
}


def load_config(path: Optional[str] = None) -> dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Invalid entries are reported through the logger and replaced with the
    default value, so a malformed configuration never prevents start-up.
    A key ``"rider_start"`` holding ``[x, y]`` is accepted as shorthand for
    ``rider_start_x`` and ``rider_start_y``.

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

    if "rider_start" in data:
        start = data["rider_start"]
        if isinstance(start, (list, tuple)) and len(start) == 2 and all(
            isinstance(v, int) and not isinstance(v, bool) for v in start
        ):
            data.setdefault("rider_start_x", start[0])
            data.setdefault("rider_start_y", start[1])
        else:
            logger.warning("Config key 'rider_start' must be [x, y] integers; ignored.")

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
        if key in ("rider_start_x", "rider_start_y") and not 0 <= value <= MAP_SIZE:
            logger.warning("Config key '%s' must be within 0-%d; using default %s.",
                           key, MAP_SIZE, default)
            continue
        config[key] = value
    return config
