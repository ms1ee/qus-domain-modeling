"""Global variable store shared across the simulator modules.

The store is a simple dictionary keyed by string names. The key ``"riders"``
holds the list of active ``Rider`` objects. ``_init()`` resets every key to its
default value and is called once during system start-up.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Default keys:
        riders: empty rider list.
        orders: empty order list.
        funds: 0 (overwritten by the system start-up routine).
        rider_id_counter: 0.
        running: True.
        current_tick: 0.
    """
    _store.clear()
    _store["riders"] = []
    _store["orders"] = []
    _store["funds"] = 0
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["current_tick"] = 0


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key):
    """Return the value stored under ``key`` or ``None`` if it is missing.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or None.
    """
    return _store.get(key)


_init()
