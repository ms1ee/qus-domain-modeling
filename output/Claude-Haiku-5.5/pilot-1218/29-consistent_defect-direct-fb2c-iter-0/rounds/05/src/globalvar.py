"""Global variable store shared by all simulator modules.

Values are kept in a module-level dictionary and accessed through
``set_value`` and ``get_value``. ``_init`` resets every value to its
default, and it is called automatically when the module is first imported.
"""

from typing import Any, Dict

DEFAULT_PARAMS: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "rider_start_x": 435,
    "rider_start_y": 385,
    "map_size": 800,
    "cell_size": 100,
    "grid_cells": 8,
}

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values.

    Keys set by this function:
        funds: System fund balance (int, may be negative).
        riders: Dynamic list of Rider objects (key "riders").
        rider_id_counter: Last issued rider ID.
        running: Main loop control flag.
        time: Current simulated tick.
        orders: List of every Order created in this session.
        params: System parameters (may be overridden from a config file).
    """
    global _global_dict
    _global_dict = {
        "funds": int(DEFAULT_PARAMS["initial_funds"]),
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "params": dict(DEFAULT_PARAMS),
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
