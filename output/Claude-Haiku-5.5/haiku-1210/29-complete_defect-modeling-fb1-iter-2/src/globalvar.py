"""Process-wide global variable store for the food delivery dispatch simulator.

Keys used by the program:
    "funds"            -> int, system funds (may be negative)
    "riders"           -> list[Rider], dynamic rider list
    "rider_id_counter" -> int, last issued rider id
    "is_running"       -> bool, main loop control flag
    "simulated_time"   -> int, current simulation tick
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default initial values."""
    global _store
    _store = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "simulated_time": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
