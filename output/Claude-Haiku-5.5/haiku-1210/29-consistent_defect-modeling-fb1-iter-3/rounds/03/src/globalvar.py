"""Process-wide key/value store for shared simulation state.

The store holds the rider list (key ``"riders"``), the system funds, the
rider ID counter, the running flag, the simulated tick and the order ID
counter.  ``_init()`` resets the store to its default values.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default system parameters.

    Defaults:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        is_running: True
        current_tick: 0
        order_id_counter: 0
    """
    global _store
    _store = {
        "riders": [],
        "funds": 1000,
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "order_id_counter": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
