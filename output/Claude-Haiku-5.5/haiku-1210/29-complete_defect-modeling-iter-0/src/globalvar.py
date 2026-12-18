"""Process-wide global variable storage for the dispatch simulator.

The store is a simple dictionary that is reset by ``_init()``. Other modules
use ``set_value`` and ``get_value`` to share state such as the rider list,
the system funds and the simulated tick counter.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Default keys:
        riders: empty list of Rider objects.
        funds: system fund balance (integer, may be negative).
        rider_id_counter: auto-increment counter for rider IDs.
        running_state: boolean controlling the main loop.
        tick: simulated time, one unit per tick.
        orders: list of created orders.
        system: the active SystemManager instance (or None).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running_state": True,
        "tick": 0,
        "orders": [],
        "system": None,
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
