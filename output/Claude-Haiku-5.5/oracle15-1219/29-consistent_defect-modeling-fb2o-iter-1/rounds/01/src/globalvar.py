"""Global variable store shared across the dispatch simulator.

System-wide state (funds, rider list, rider ID counter, running flag and the
simulated clock) is kept in a module-level dictionary so that any module can
read or update it through :func:`get_value` and :func:`set_value`.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its initial values.

    Initial values:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        running: True
        current_tick: 0
    """
    _store.clear()
    _store.update(
        {
            "funds": 1000,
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
    """Return the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)


_init()
