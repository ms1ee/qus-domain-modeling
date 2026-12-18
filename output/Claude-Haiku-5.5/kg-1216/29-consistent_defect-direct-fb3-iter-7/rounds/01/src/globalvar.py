"""Global variable store shared by the dispatch simulator modules.

The store is a simple module-level dictionary. Keys used across the program:

* ``funds``: system funds (int, may be negative).
* ``riders``: list of ``Rider`` objects.
* ``rider_id_counter``: last issued rider id (int).
* ``running``: main loop control flag (bool).
* ``orders``: list of ``Order`` objects.
* ``sim_time``: current simulation tick (int).
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default system values.

    Sets system funds to 1000, an empty rider list, the rider id counter to
    0, the running flag to True, an empty order list and the simulation time
    to 0.
    """
    _store.clear()
    _store.update({
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "orders": [],
        "sim_time": 0,
    })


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
