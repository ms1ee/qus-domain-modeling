"""Global variable store and shared system configuration.

The store is a module-level dictionary accessed through ``set_value`` and
``get_value``. The key ``"riders"`` holds a ``list[Rider]``. Other keys hold
funds, the simulation tick, ID counters, the order list, the running flag and
the system configuration.
"""

from typing import Any, Dict

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 3000,
    "rider_cost": 500,
    "max_riders": 20,
    "max_orders_per_rider": 3,
    "load_penalty": 150,
    "recruit_distance": 400,
    "delivery_fee": 60,
    "rider_upkeep_per_tick": 1,
    "state_file": "dispatch_state.json",
}

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Creates the empty rider list, sets the rider ID counter to 0, the
    running flag to True, the simulated time to 0 and the funds to the
    configured initial amount.
    """
    global _global_dict
    _global_dict = {
        "config": dict(DEFAULT_CONFIG),
        "funds": DEFAULT_CONFIG["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "order_counter": 0,
        "orders": [],
        "running": True,
        "time": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if missing.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or the default.
    """
    return _global_dict.get(key, default)


def config_value(key: str) -> Any:
    """Return a configuration parameter, falling back to defaults.

    Args:
        key: Configuration key, one of ``DEFAULT_CONFIG``.

    Returns:
        The configured value for ``key``.
    """
    config = _global_dict.get("config") or DEFAULT_CONFIG
    return config.get(key, DEFAULT_CONFIG[key])


def current_tick() -> int:
    """Return the current simulated time (tick) as an integer.

    Returns:
        The current tick number.
    """
    return int(_global_dict.get("time", 0) or 0)


_init()
