"""Global variable store shared across the dispatch simulator.

The store is a simple module-level dictionary. ``_init()`` resets it to the
default system parameters. ``set_value`` and ``get_value`` provide access to
individual entries, e.g. the ``"riders"`` key which holds the list of Rider
objects.
"""

from __future__ import annotations

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default system parameters.

    Default values:
        funds: 1000 (supports rider recruitment and operating costs)
        riders: empty list of Rider objects
        rider_id_counter: 0 (ensures unique rider IDs)
        is_running: True (controls the main loop)
        current_tick: 0 (simulated time)
        recruit_threshold: 300 (minimum funds required to recruit)
        recruit_cost: 500 (cost deducted per recruited rider)
        rider_speed: 10 (speed of newly recruited riders, units/tick)
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "recruit_threshold": 300,
        "recruit_cost": 500,
        "rider_speed": 10,
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
