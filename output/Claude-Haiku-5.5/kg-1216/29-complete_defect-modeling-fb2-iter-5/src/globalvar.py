"""Global variable store shared by the dispatch system modules.

Keys used by the system:
    riders (list[Rider]), funds (int), rider_id_counter (int),
    is_running (bool), current_tick (int), orders (list[Order]),
    pending_orders (list[Order]).
"""

from typing import Any

_store: dict = {}


def _init() -> None:
    """Reset the global store to its initial values."""
    global _store
    _store = {
        "riders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "orders": [],
        "pending_orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key."""
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under key, or default if absent."""
    return _store.get(key, default)


_init()
