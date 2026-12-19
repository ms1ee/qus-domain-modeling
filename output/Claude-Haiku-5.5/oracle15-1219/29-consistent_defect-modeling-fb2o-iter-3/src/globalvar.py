"""Process-wide global variable store for the food delivery dispatch simulator.

The store is a simple module-level dictionary. The interface exposes two
helpers, ``set_value`` and ``get_value``, plus ``_init`` which resets the
store to its default values (funds, rider list, counters, running state).
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        funds: 1000 (system funds available for rider recruitment)
        riders: empty list of Rider objects (key "riders")
        rider_id_counter: 0 (ensures unique rider IDs)
        order_id_counter: 0 (ensures unique order IDs)
        is_running: True (controls the main loop)
        tick: 0 (current simulated time)
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "is_running": True,
        "tick": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Fetch a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


# Populate defaults so the store is usable even before init_system() runs.
_init()
