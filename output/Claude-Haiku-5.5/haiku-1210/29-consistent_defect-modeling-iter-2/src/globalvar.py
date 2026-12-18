"""Global variable storage for the food delivery dispatch simulator.

This module provides a simple key/value store that holds the shared
runtime state (system funds, rider list, rider ID counter, running flag,
simulated time and order list). The store is reset by ``_init()``.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its default values.

    Default values:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        is_running: True
        current_time: 0
        orders: empty list
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_time": 0,
        "orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or None if the key does not exist.
    """
    return _global_dict.get(key)


# Initialize the store on import so that accessors are always usable.
_init()
