"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary. Calling :func:`_init` resets it to the
default values required by the system initialization section of the PRD.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Default values:
        riders: empty list of Rider objects (dynamic CRUD list).
        rider_id_counter: 0 (auto-incrementing rider identifier source).
        running_state: True (controls the main loop).
        funds: 0 (integer, may become negative).
        current_tick: 0 (simulated time, one unit per tick).
        orders: empty list of every order created so far.
        pending_orders: orders that are waiting for a rider.
    """
    global _store
    _store = {
        "riders": [],
        "rider_id_counter": 0,
        "running_state": True,
        "funds": 0,
        "current_tick": 0,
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


def get_value(key: str, default: Any = None) -> Any:
    """Return the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _store.get(key, default)


_init()
