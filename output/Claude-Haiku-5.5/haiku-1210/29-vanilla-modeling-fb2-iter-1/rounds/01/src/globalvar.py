"""Process-wide global variable store used by the dispatch simulator.

The store is a simple dictionary. ``_init()`` resets it to the default
values defined by the system specification. Other modules read and write
shared state (funds, rider list, tick counter, ...) through ``set_value``
and ``get_value``.
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its default values.

    Defaults:
        funds: 1000 (startup capital)
        riders: empty list of Rider objects
        rider_id_counter: 0
        running: True
        current_tick: 0
        orders: empty list of Order objects
        order_id_counter: 0
    """
    global _global_vars
    _global_vars = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "current_tick": 0,
        "orders": [],
        "order_id_counter": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (e.g. ``"riders"``).
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_vars.get(key, default)


_init()
