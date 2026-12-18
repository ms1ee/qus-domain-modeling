"""Global variable store shared across the dispatch simulator.

The store holds system-wide values such as system funds, the rider list,
the rider ID counter, the running flag, the simulated time and the order
list. Access is done through :func:`set_value` and :func:`get_value`.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        system_funds: 1000
        riders: empty list
        rider_id_counter: 0
        system_running: True
        time: 0
        orders: empty list
    """
    _store.clear()
    _store.update(
        {
            "system_funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "system_running": True,
            "time": 0,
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


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
