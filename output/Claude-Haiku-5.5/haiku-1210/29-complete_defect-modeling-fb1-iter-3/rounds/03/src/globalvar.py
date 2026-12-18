"""Global variable store shared by the dispatch simulator modules.

The store is a simple dictionary wrapped by ``set_value`` and ``get_value``.
``_init`` resets it to the default system values.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default system values.

    Sets funds to 0, creates an empty rider list, resets the rider ID
    counter, marks the system as running and sets the tick counter to 0.
    """
    _store.clear()
    _store.update(
        {
            "funds": 0,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "current_tick": 0,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (e.g. ``"riders"``).
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)


_init()
