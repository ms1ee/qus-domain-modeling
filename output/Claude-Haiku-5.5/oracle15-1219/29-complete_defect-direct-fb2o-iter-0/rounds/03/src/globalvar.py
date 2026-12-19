"""Process-wide global variable store.

Holds shared runtime state such as the rider list (key ``"riders"``),
the rider ID counter, the running flag, system funds and the simulated tick.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Initialise (or reset) the global variable dictionary.

    Sets the default values used by the system:
        riders: empty list of Rider objects
        rider_id_counter: 0
        running: True
        funds: 0
        tick: 0
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "funds": 0,
        "tick": 0,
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
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
