"""Global variable store for the food delivery dispatch simulator.

The store holds the shared runtime state of the simulation, such as the
system funds, the rider list, the rider ID counter, the running flag and the
simulated clock. Keys used by the program:

* ``funds`` - integer system balance (may be negative).
* ``riders`` - ``list[Rider]`` of all riders currently managed.
* ``rider_id_counter`` - last rider ID that was handed out.
* ``running`` - boolean controlling the main loop.
* ``tick`` - current simulated time (number of ticks elapsed).
* ``orders`` - list of every ``Order`` created so far.
* ``order_history`` - list of dictionaries describing completed orders.
"""

from typing import Any, Dict

import config

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default initial values.

    Initial values:
        * funds: ``config.INITIAL_FUNDS``
        * riders: empty list
        * rider_id_counter: 0
        * running: True
        * tick: 0
        * orders: empty list
        * order_history: empty list
    """
    _store.clear()
    _store.update(
        {
            "funds": config.INITIAL_FUNDS,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
            "order_history": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _store.get(key)


# Make sure the store is usable even if init_system() has not been called.
_init()
