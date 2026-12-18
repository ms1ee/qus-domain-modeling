"""Process-wide global variable store shared by the simulator modules.

Keys in use:
    "riders"           -> list[Rider]
    "orders"           -> list[Order]
    "funds"            -> int (may be negative)
    "rider_id_counter" -> int
    "order_counter"    -> int
    "is_running"       -> bool
    "current_tick"     -> int
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Called at import time and again by ``system.init_system()``.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "riders": [],
            "orders": [],
            "funds": 0,
            "rider_id_counter": 0,
            "order_counter": 0,
            "is_running": True,
            "current_tick": 0,
        }
    )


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
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
