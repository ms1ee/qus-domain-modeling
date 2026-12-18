"""Global variable store shared by all simulator modules.

The store is a simple module-level dictionary. ``_init()`` resets it to the
default values used by the system, and ``set_value`` / ``get_value`` provide
access by key. The key ``"riders"`` holds the list of ``Rider`` objects.
"""

from __future__ import annotations

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        riders: empty list of Rider objects.
        funds: 0 (integer, may become negative).
        rider_id_counter: 0 (auto-incrementing rider identifier source).
        running_state: True (controls the main loop).
        tick: 0 (simulated time).
        config: empty dict (filled by ``system.init_system``).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running_state": True,
        "tick": 0,
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
