"""Process-wide global variable storage.

Values are kept in a module-level dictionary so that any module can share
simulation state (riders, orders, funds, tick counter, ...) without passing
references around. Call ``_init()`` to reset the storage to defaults.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global storage to its default contents."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "orders": [],
        "pending_orders": [],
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
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
