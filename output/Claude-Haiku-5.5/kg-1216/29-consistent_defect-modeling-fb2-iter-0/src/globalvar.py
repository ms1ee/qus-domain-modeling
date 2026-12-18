"""Global variable storage for the food delivery dispatch simulator.

This module keeps the shared runtime state (system funds, rider list,
rider ID counter, running flag, simulated time, orders) in a single
dictionary so that all other modules can access it consistently.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values.

    Default values:
        funds: 1000 (used for rider recruitment and operational costs)
        riders: empty list of Rider objects
        rider_id_counter: 0 (auto-incrementing rider IDs)
        is_running: True (controls the main loop)
        simulated_time: 0 (number of elapsed ticks)
        orders: empty list of all Order objects
        pending_orders: empty list of orders waiting for a rider
    """
    global _store
    _store = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "simulated_time": 0,
        "orders": [],
        "pending_orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given global key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable (e.g. "riders").

    Returns:
        The stored value, or None if the key does not exist.
    """
    return _store.get(key)


_init()
