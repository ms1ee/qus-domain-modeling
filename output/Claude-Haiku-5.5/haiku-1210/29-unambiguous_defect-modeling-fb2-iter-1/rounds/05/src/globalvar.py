"""Process-wide global variable store.

The store is a simple dictionary that the rest of the program uses to share
mutable system state (funds, riders, orders, simulated tick, and so on).
Call ``_init()`` to reset the store to its default values.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Default keys:
        riders: empty rider list.
        orders: empty order history list.
        rider_id_counter: 0 (rider IDs are unique and auto-incremented).
        is_running: True (controls the main loop).
        tick: 0 (simulated time).
        funds: 0 (overwritten by the system manager with the configured amount).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "tick": 0,
        "funds": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is absent.
    """
    return _global_dict.get(key, default)


_init()
