"""Process-wide shared variables for the food delivery dispatch simulator.

A single dictionary holds global state. Keys used across the program:
``"funds"`` (int), ``"riders"`` (list of Rider), ``"rider_id_counter"`` (int),
``"running"`` (bool), ``"tick"`` (int), ``"orders"`` (active orders),
``"order_history"`` (completed orders) plus the configurable parameters.
"""

import copy
from typing import Any, Dict

import config

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their startup values.

    Sets the system funds, empty rider list, rider ID counter at 0, running
    state True, tick at 0 and empty order lists.

    Returns:
        None
    """
    _store.clear()
    _store.update(copy.deepcopy(config.DEFAULT_SETTINGS))
    _store["funds"] = config.DEFAULT_SETTINGS["initial_funds"]
    _store["riders"] = []
    _store["orders"] = []
    _store["order_history"] = []
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["tick"] = 0


def set_value(key: str, value: Any) -> None:
    """Store a global value.

    Args:
        key: Name of the global variable.
        value: Value to store.

    Returns:
        None
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Fetch a global value.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
