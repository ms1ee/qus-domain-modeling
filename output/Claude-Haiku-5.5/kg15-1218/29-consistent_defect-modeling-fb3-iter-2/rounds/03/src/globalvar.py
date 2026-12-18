"""Process-wide storage for shared simulator state.

The dispatch simulator keeps a small set of global values (funds, riders,
counters, the running flag and the simulated clock). They are stored in a
single dictionary so that every module reads and writes the same state.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global values to their startup defaults.

    Calling this function again clears any previous state, which makes it
    safe to restart the simulation inside one process.
    """
    _store.clear()
    _store.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "is_running": True,
            "current_time": 0,
            "orders": [],
            "order_counter": 0,
            "config": {},
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global value.
        value: The value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global value.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)


_init()
