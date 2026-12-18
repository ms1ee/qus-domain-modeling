"""Process-wide global variable store.

The store is a simple dictionary that holds shared runtime state such as
system funds, the rider list, the rider ID counter, the running flag and
the simulated tick counter.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Default values:
        funds: 1000 (initial system funds)
        riders: empty list of Rider objects
        rider_id_counter: 0 (last assigned rider ID)
        running: True (main loop control flag)
        orders: empty list of Order objects
        tick: 0 (simulated time)
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "orders": [],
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
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
