"""Global variable store shared by the dispatch simulator modules.

The store is a simple process-wide dictionary. Keys used by the program:

* ``"funds"``: system funds (int, may be negative).
* ``"riders"``: list of :class:`rider.Rider` objects.
* ``"rider_id_counter"``: last issued rider ID.
* ``"running"``: whether the main loop should keep running.
* ``"orders"``: list of every :class:`order_model.Order` created.
* ``"tick"``: current simulated time.
* ``"config"``: configuration dictionary loaded from JSON.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default startup values.

    Sets funds, an empty rider list, the rider ID counter, the running
    flag, an empty order list, the tick counter and an empty config.
    """
    global _store
    _store = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "orders": [],
        "tick": 0,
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
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
