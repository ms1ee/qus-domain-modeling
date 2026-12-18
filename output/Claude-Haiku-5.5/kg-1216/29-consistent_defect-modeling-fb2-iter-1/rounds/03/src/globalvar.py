"""Process-wide key/value store for shared simulation state.

Keys used by the program:
    funds (int), rider_id_counter (int), is_running (bool),
    current_tick (int), riders (list[Rider]).
"""

from typing import Any, Dict

import config

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and load the default values."""
    global _global_dict
    _global_dict = {
        "funds": config.INITIAL_FUNDS,
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "riders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)
