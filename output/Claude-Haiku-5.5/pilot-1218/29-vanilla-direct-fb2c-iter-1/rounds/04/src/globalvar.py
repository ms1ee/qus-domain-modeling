"""Process-wide key/value store shared by the dispatch simulator.

Keys used across the program:
    "funds"            int, system funds (supports negative values)
    "riders"           list[Rider], dynamic rider list
    "rider_id_counter" int, last assigned rider id
    "running"          bool, controls the main loop
    "time"             int, current simulation tick
    "pending_orders"   list[Order], orders waiting for a rider
    "orders"           list[Order], full order history
    "recruit_cost"     int, cost of recruiting one rider
    "recruit_min_funds" int, minimum funds required to recruit
    "rider_speed"      int, speed given to newly created riders
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to an empty dictionary."""
    global _global_dict
    _global_dict = {}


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
