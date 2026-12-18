"""Process-wide key/value store for shared system state.

Keys used by the program:
    "riders"        -> list[Rider]
    "orders"        -> list[Order] (all orders ever created)
    "order_counter" -> int, last issued order id
    "tick"          -> int, current simulated time
    "is_running"    -> bool, main loop control
    "system"        -> SystemManager instance
"""

from typing import Any

_store: dict = {}


def _init() -> None:
    """Reset the global store to its initial state."""
    _store.clear()
    _store.update(
        {
            "riders": [],
            "orders": [],
            "order_counter": 0,
            "tick": 0,
            "is_running": True,
            "system": None,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
