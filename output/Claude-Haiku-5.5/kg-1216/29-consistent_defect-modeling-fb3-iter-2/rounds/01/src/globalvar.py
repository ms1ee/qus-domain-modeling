"""Global variable store for the food delivery dispatch simulator.

The store is a module-level dictionary accessed through ``set_value`` and
``get_value``. The keys used across the program are:

    funds, riders, rider_id_counter, is_running, current_tick,
    pending_orders, orders, order_counter
"""

from typing import Any, Dict

INITIAL_FUNDS = 1000

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its start-up default value.

    System funds start at 1000, the rider list is empty, the rider ID counter
    starts at 0, the simulation is running and the tick counter starts at 0.
    """
    _store.clear()
    _store["funds"] = INITIAL_FUNDS
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["is_running"] = True
    _store["current_tick"] = 0
    _store["pending_orders"] = []
    _store["orders"] = []
    _store["order_counter"] = 0


def set_value(key, value) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` if the key has never been set.
    """
    return _store.get(key)


_init()
