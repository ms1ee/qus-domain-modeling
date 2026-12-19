"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary accessed through ``set_value`` and
``get_value``. The key ``"riders"`` holds a ``list[Rider]``.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its startup defaults.

    Sets system funds to 1000, an empty rider list, rider and order ID
    counters to 0, the running flag to True and the simulated tick to 0.
    """
    _store.clear()
    _store.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "orders": [],
            "order_id_counter": 0,
            "running": True,
            "tick": 0,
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
