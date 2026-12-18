"""Process-wide shared variables for the food delivery dispatch simulator.

The module keeps a single key/value store. Keys used across the program:

* ``riders``: ``list[Rider]`` - the dynamic list of riders.
* ``rider_id_counter``: last assigned rider ID.
* ``order_id_counter``: last assigned order ID.
* ``orders``: list of every order created during the session.
* ``funds``: system funds (integer, may be negative).
* ``running``: boolean controlling the main command loop.
* ``tick``: current simulated time (one unit per tick).
* Configuration parameters: ``hire_threshold``, ``hire_cost``,
  ``delivery_fee``, ``fuel_divisor``, ``rider_speed``.
"""

from __future__ import annotations

from typing import Any

_store: dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Called at import time and by ``system.init_system``. The rider list starts
    empty, the rider ID counter starts at 0, the system is running, and the
    initial funds allow the first rider to be recruited.
    """
    global _store
    _store = {
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "orders": [],
        "funds": 300,
        "running": True,
        "tick": 0,
        "hire_threshold": 300,
        "hire_cost": 300,
        "delivery_fee": 100,
        "fuel_divisor": 10,
        "rider_speed": 50,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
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
