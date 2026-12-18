"""Process-wide global variable store.

The store is a simple key/value dictionary shared by the simulator modules.
Call ``_init()`` once at startup to (re)initialise the default values.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Initialise the global store with the default system parameters.

    Keys set by default:
        funds (int): system funds, starts at 1000.
        riders (list): list of Rider objects, starts empty.
        rider_id_counter (int): last issued rider ID, starts at 0.
        is_running (bool): main loop control flag, starts True.
        current_tick (int): simulated time, starts at 0.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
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
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


# Make the store usable even if _init() is never called explicitly.
_init()
