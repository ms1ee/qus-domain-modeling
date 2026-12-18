"""Process-wide global variable store for the dispatch simulator.

Keys used across the program:
    funds (int), riders (list[Rider]), rider_id_counter (int),
    running (bool), tick (int), orders (list[Order]).
"""

from typing import Any, Dict

import config

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its default value."""
    _store.clear()
    _store["funds"] = config.INITIAL_FUNDS
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["tick"] = 0
    _store["orders"] = []


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if missing.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
