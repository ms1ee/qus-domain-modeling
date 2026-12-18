"""Process-wide key/value store for shared simulation state.

Keys used by the program:
    "riders"         -> list[Rider]
    "current_tick"   -> int
    "running_state"  -> bool
    "system"         -> SystemManager
    "order_manager"  -> OrderManager
"""

from __future__ import annotations

from typing import Any

_store: dict[str, Any] = {}


def _init() -> None:
    """(Re)initialize the global store with default values."""
    _store.clear()
    _store.update(
        {
            "riders": [],
            "current_tick": 0,
            "running_state": True,
            "system": None,
            "order_manager": None,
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
    """Retrieve a value from the global store.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
