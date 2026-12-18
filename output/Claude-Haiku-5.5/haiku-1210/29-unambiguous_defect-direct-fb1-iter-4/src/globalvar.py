"""Process-wide key/value storage shared by all modules.

Keys used by the program:
    funds, riders, rider_id_counter, running, time, orders, grid_map,
    and the configurable parameters rider_cost, max_riders, delivery_fee,
    load_penalty, max_orders_per_rider.
"""

from typing import Any

_global_dict: dict = {}

DEFAULT_INITIAL_FUNDS = 5000


def _default_grid_map():
    """Return the default 8x8 grid map (cell dicts with centre coordinates)."""
    return [
        [{"row": r, "col": c, "center": (c * 100 + 50, r * 100 + 50)} for c in range(8)]
        for r in range(8)
    ]


def _init() -> None:
    """Reset the global store to its default values.

    Sets a sufficient initial system fund (enough to recruit at least 10
    riders), an empty rider list, the rider ID counter to 0, the running flag
    to True, the simulated clock to 0, the default system parameters and the
    8x8 grid map.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "funds": DEFAULT_INITIAL_FUNDS,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "time": 0,
            "orders": [],
            "grid_map": _default_grid_map(),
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
