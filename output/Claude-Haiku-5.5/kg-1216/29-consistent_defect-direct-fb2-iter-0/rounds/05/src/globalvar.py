"""Process-wide key/value store shared between simulator modules.

The store holds system funds, the rider list (key ``"riders"``), id counters,
the order list, the running flag and the simulated clock.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values."""
    global _store
    _store = {
        "system_funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "orders": [],
        "system_running": True,
        "current_tick": 0,
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if absent.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


def next_counter(key: str) -> int:
    """Increment an integer counter stored under ``key`` and return it.

    Args:
        key: Name of the counter variable.

    Returns:
        The new counter value (starting from 1).
    """
    value = int(_store.get(key, 0)) + 1
    _store[key] = value
    return value


_init()
