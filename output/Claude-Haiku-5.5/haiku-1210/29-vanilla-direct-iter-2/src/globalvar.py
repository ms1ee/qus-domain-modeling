"""Global variable store shared by the food delivery dispatch simulator.

The store is a module-level dictionary. ``_init()`` resets it to the default
system values, while ``set_value`` and ``get_value`` read and write entries.
The key ``"riders"`` holds a ``list[Rider]``.
"""

from typing import Any, Dict, Optional

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global dictionary to its default values."""
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Optional[Any] = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
