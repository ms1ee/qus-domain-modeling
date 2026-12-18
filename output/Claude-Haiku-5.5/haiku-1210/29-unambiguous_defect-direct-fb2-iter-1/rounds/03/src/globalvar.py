"""Global variable store shared by the simulator modules.

The store is a plain dictionary. Keys used across the program:

* ``riders``: list of Rider objects (dynamic array).
* ``tick``: current simulated time (int).
* ``funds``: system fund balance (int, may be negative).
* ``rider_id_counter``: last issued rider id (int).
* ``order_counter``: last issued order id (int).
* ``orders``: list of every Order created (list).
* ``running``: main loop control flag (bool).
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Creates an empty rider list, tick 0, zero funds, zero id counters,
    an empty order list and sets the running flag to True.
    """
    _store.clear()
    _store.update({
        "riders": [],
        "tick": 0,
        "funds": 0,
        "rider_id_counter": 0,
        "order_counter": 0,
        "orders": [],
        "running": True,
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
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
