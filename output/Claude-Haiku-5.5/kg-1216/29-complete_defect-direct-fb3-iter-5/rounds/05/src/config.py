"""System-wide configuration defaults and JSON persistence helpers.

All tunable parameters live in DEFAULT_SETTINGS. A JSON file may override any
of them; unknown keys are ignored with a warning.
"""

import json
import logging
from typing import Any, Dict

LOGGER = logging.getLogger("dispatch.config")

MAP_SIZE = 800          # Map is 800 x 800 units.
CELL_SIZE = 100         # Each grid cell is 100 x 100 units.
GRID_CELLS = 8          # 8 x 8 grid (64 cells).
DISTANCE_PAY_UNIT = 10  # Rider pay grows by 1 unit per 10 units of distance.

DEFAULT_SETTINGS: Dict[str, Any] = {
    "initial_funds": 300,        # Funds at startup (enough to recruit one rider).
    "recruit_threshold": 300,    # Recruit a rider when funds >= this value.
    "recruit_cost": 300,         # Funds consumed by recruiting one rider.
    "max_riders": 50,            # Safety cap on simultaneous riders.
    "rider_speed": 10,           # Movement speed in units per tick.
    "max_orders_per_rider": 3,   # Maximum queued orders for one rider.
    "load_penalty": 100,         # Assignment score penalty per queued order.
    "order_fee": 100,            # Income collected per delivered order.
    "rider_pay_base": 50,        # Base rider pay per delivered order.
    "start_x": 450,              # Depot: centre of the middle grid cell, (400 // 100) * 100 + 50.
    "start_y": 450,
    "max_ticks_per_order": 100000,  # Guard for the 'start' simulation loop.
}


def load_config(path: str) -> Dict[str, Any]:
    """Load settings from a JSON file, merged over the defaults.

    Args:
        path: Path to a JSON file. Either a flat mapping of setting names to
            integers, or an object with a "settings" mapping.

    Returns:
        A new dictionary containing every known setting. A missing or invalid
        file yields the defaults.
    """
    settings = dict(DEFAULT_SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        LOGGER.info("No config file at %s; using defaults", path)
        return settings
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read config %s: %s", path, exc)
        return settings

    overrides = data.get("settings", data) if isinstance(data, dict) else {}
    if not isinstance(overrides, dict):
        LOGGER.warning("Config %s has an invalid structure; using defaults", path)
        return settings

    for key, value in overrides.items():
        if key not in DEFAULT_SETTINGS:
            LOGGER.warning("Ignoring unknown config key %r", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            LOGGER.warning("Ignoring non-integer value for %r", key)
            continue
        settings[key] = value
    return settings


def save_state(path: str, payload: Dict[str, Any]) -> None:
    """Write a JSON-serialisable state snapshot to disk.

    Args:
        path: Destination file path.
        payload: Dictionary to serialise.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
