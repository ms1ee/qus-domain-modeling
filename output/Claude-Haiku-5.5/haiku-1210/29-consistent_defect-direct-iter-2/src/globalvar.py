"""Global variable store shared by the dispatch simulator modules.

All shared runtime state (funds, riders, orders, simulated time and the
running flag) lives in a single dictionary. Other modules access it only
through ``set_value`` and ``get_value`` so the storage stays encapsulated.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default system values.

    Default values:
        funds: 1000 (used for rider recruitment and operating costs).
        riders: empty list of Rider objects.
        rider_id_counter: 0 (source of unique rider IDs).
        running: True (controls the main loop).
        time: 0 (simulated tick counter).
        orders: empty list of all orders created so far.
        pending_orders: empty list of orders awaiting a rider.
    """
    global _store
    _store = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or None if the key does not exist.
    """
    return _store.get(key)


_init()
