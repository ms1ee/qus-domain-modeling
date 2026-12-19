"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary accessed through ``set_value`` and
``get_value``. Well-known keys used by the program are:

    funds, riders, rider_counter, running, tick, orders, config
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its empty default state.

    The ``riders`` key always holds a list of ``Rider`` objects once the
    system has been initialised.
    """
    global _store
    _store = {
        "riders": [],
        "funds": 0,
        "rider_counter": 0,
        "running": False,
        "tick": 0,
        "orders": [],
        "config": {},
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
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
