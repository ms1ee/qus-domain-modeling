"""Process-wide key/value storage shared by all modules.

Keys used by the program:
    funds, riders, rider_id_counter, running, time, orders, grid_map,
    and the configurable parameters rider_cost, max_riders, delivery_fee,
    load_penalty, max_orders_per_rider.
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store to its default values.

    The rider list starts empty, the rider ID counter starts at 0, the
    system is marked as running and the simulated clock starts at 0.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "funds": 0,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "time": 0,
            "orders": [],
            "grid_map": None,
            "rider_cost": 200,
            "max_riders": 20,
            "delivery_fee": 30,
            "load_penalty": 100,
            "max_orders_per_rider": 2,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` when missing.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or the default.
    """
    return _global_dict.get(key, default)


_init()
