"""Global configuration constants and overridable system settings.

Fixed map geometry lives in module-level constants. Economic and fleet
parameters live in ``SETTINGS`` and may be overridden from a JSON file via
:func:`load_settings`.
"""

import json
import logging

logger = logging.getLogger(__name__)

MAP_SIZE = 800
"""Side length of the square map in units (coordinates range 0..MAP_SIZE)."""

CELL_SIZE = 100
"""Side length of one grid cell in units."""

GRID_SIZE = 8
"""Number of grid cells along each axis (8x8 grid)."""

HALF_CELL = CELL_SIZE // 2
"""Offset from a street line to a cell center."""

SETTINGS = {
    "initial_funds": 2000,
    "recruit_cost": 500,
    "delivery_fee": 150,
    "min_riders": 2,
    "max_riders": 12,
    "rider_speed_min": 40,
    "rider_speed_max": 60,
    "load_penalty": 150,
}
"""Overridable system parameters (units: funds in integer currency units,
speeds in units per tick, penalties in distance units)."""


def load_settings(path):
    """Load overridable system parameters from a JSON file.

    The file may either be a flat mapping of setting names to values or a
    mapping containing a ``"settings"`` key with such a mapping. Unknown keys
    are ignored with a warning.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        dict: A copy of the effective settings after applying overrides.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Configuration file is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Configuration root must be a JSON object")

    overrides = data.get("settings", data)
    if not isinstance(overrides, dict):
        raise ValueError("'settings' must be a JSON object")

    for key, value in overrides.items():
        if key not in SETTINGS:
            logger.warning("Ignoring unknown configuration key: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Setting '{key}' must be a non-negative integer")
        SETTINGS[key] = value

    if SETTINGS["rider_speed_min"] > SETTINGS["rider_speed_max"]:
        raise ValueError("rider_speed_min must not exceed rider_speed_max")
    if SETTINGS["min_riders"] > SETTINGS["max_riders"]:
        raise ValueError("min_riders must not exceed max_riders")

    logger.info("Configuration loaded from %s", path)
    return dict(SETTINGS)
