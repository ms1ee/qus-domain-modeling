"""Global variable storage shared across the dispatch simulator.

The store is a simple module-level dictionary. Call ``_init()`` to reset it
to default values, ``set_value()`` to write a key and ``get_value()`` to read
one. Well-known keys include:

* ``system_funds``   - integer fund balance (may be negative)
* ``riders``         - list of ``Rider`` objects
* ``rider_id_counter`` - last rider ID issued
* ``orders``         - list of ``Order`` objects (full history)
* ``order_id_counter`` - last order ID issued
* ``system_running`` - boolean main-loop control flag
* ``current_tick``   - simulated time in ticks
* ``config``         - dictionary of loaded system parameters
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store to its default values.

    Creates fresh containers for riders and orders so that repeated
    initialisation never shares mutable state between runs.
    """
    global _global_dict
    _global_dict = {
        "system_funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "orders": [],
        "order_id_counter": 0,
        "system_running": True,
        "current_tick": 0,
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` if the key has never been set.
    """
    return _global_dict.get(key)


_init()
