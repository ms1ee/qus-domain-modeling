"""Process-wide key/value store acting as the system's global variable table.

Keys used by the program:
    "riders"            list[Rider]
    "orders"            list[Order] (order history, including active orders)
    "funds"             int, may be negative
    "rider_id_counter"  int, auto-incrementing rider identifier source
    "running"           bool, controls the main loop
    "tick"              int, current simulated time
    "grid_map"          8x8 list of grid cell centre points
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global table to its default empty state."""
    global _global_dict
    _global_dict = {}
    _global_dict["riders"] = []
    _global_dict["orders"] = []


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
