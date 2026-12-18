"""Process-wide global variable store for the dispatch simulator.

The store is a simple dictionary shared by all modules. ``_init()`` resets
every key to its default value and is called once at startup by
``system.init_system()``.

Keys used across the program:
    riders (list[Rider]), rider_id_counter (int), funds (int),
    running (bool), current_tick (int), orders (list[Order]),
    pending_orders (list[Order]), order_counter (int).
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Riders list is empty, rider ID counter is 0, the system is running,
    simulated time starts at tick 0 and the order lists are empty.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "funds": 0,
            "running": True,
            "current_tick": 0,
            "orders": [],
            "pending_orders": [],
            "order_counter": 0,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (for example ``"riders"``).
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)
