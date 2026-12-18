"""Global variable store for the food delivery dispatch simulator.

Keys used across the program:
    "riders"            list[Rider]  active riders
    "rider_id_counter"  int          last issued rider id
    "running"           bool         main loop control flag
    "funds"             int          system fund balance (may be negative)
    "tick"              int          current simulated time
    "orders"            list[Order]  all orders created in this session
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its default value."""
    _store.clear()
    _store.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "funds": 0,
            "tick": 0,
            "orders": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` when the key does not exist.
    """
    return _store.get(key)


_init()
