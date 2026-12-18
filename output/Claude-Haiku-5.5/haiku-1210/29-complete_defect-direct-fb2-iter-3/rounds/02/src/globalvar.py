"""Process-wide global variable store.

Holds the rider list (key ``"riders"``), funds, counters, order lists,
the simulated tick and the running flag.
"""

from typing import Any, Optional

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store and populate all default values.

    Defaults:
        riders: empty list of Rider objects.
        rider_id_counter: 0.
        order_counter: 0.
        orders: empty list of all orders ever created.
        pending_orders: empty list of orders waiting for a rider.
        funds: 0 (system startup sets the initial amount).
        running: True.
        tick: 0.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "order_counter": 0,
            "orders": [],
            "pending_orders": [],
            "funds": 0,
            "running": True,
            "tick": 0,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Optional[Any] = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
