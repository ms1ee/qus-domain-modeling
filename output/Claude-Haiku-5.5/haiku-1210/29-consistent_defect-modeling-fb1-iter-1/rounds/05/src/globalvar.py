"""Global variable store shared by all simulator modules.

The store is a plain module-level dictionary. ``_init()`` resets it to the
default values described in the PRD: system funds, an empty rider list,
the rider ID counter, the running state and the simulated tick counter.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable table to its default values.

    Keys initialised:
        funds: starting system funds (1000).
        riders: empty list of Rider objects.
        rider_id_counter: last issued rider ID (0).
        running_state: main loop control flag (True).
        tick: simulated time counter (0).
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running_state": True,
        "tick": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global table.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
