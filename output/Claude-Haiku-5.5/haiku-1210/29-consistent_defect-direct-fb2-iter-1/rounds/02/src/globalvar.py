"""Process-wide key/value store for shared simulation state.

Keys used across the program:
    funds (int), riders (list[Rider]), rider_id_counter (int),
    running (bool), orders (list[Order]), pending_orders (list[Order]),
    time (int, current simulation tick).
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values."""
    _store.clear()
    _store.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "orders": [],
            "pending_orders": [],
            "time": 0,
        }
    )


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
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
