"""Global variable storage shared by all simulator modules.

The store is a process-wide dictionary. ``_init()`` resets it to the default
system parameters defined in the PRD: system funds, the rider list, the rider
ID counter, the running flag, the simulated tick, and map constants.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the PRD default values."""
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_counter": 0,
        "map_size": 800,
        "grid_cell": 100,
        "recruit_threshold": 300,
        "recruit_cost": 300,
        "rider_speed": 10,
        "rider_start": (435, 385),
        "max_load": 3,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the global value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
