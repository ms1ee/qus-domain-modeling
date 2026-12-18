"""Process-wide key/value store holding the shared simulation state.

Keys used by the program:
    funds            -- system funds (int, may be negative)
    riders           -- list of Rider objects
    rider_id_counter -- last issued rider id (int)
    is_running       -- main loop control flag (bool)
    current_tick     -- simulated time (int)
    orders           -- list of Order objects
    config           -- active configuration dictionary
"""
from __future__ import annotations

from typing import Any

_global_dict: dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Creates a fresh rider list and order list, a zero rider id counter,
    a running flag set to True and tick zero.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "orders": [],
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
