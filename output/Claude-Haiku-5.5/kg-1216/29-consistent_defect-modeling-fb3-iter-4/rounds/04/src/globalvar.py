"""Global variable store for the food delivery dispatch simulator.

The store holds the core system data (funds, rider list, rider ID counter,
running state and simulated time). It is initialised by calling ``_init()``
and accessed through ``set_value`` / ``get_value``.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default system parameters.

    Defaults:
        funds: 1000 (used for rider recruitment and operational costs).
        riders: empty list of Rider objects.
        rider_id_counter: 0 (ensures unique rider IDs).
        running_state: True (controls the main loop).
        current_time: 0 (simulated tick counter).
    """
    global _store
    _store = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running_state": True,
        "current_time": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
