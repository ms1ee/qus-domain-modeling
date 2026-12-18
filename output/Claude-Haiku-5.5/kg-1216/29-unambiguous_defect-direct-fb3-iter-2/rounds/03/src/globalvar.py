"""Global variable store shared across the dispatch simulator modules.

The store holds the system funds, the rider list, counters, the running
flag, the simulated clock and the order collections. Values are accessed
through ``set_value`` and ``get_value``.
"""

import config

_store = {}


def _init():
    """Reset the global store to its default values.

    Default keys:
        funds, riders, rider_id_counter, running, time,
        orders, order_history, order_id_counter
    """
    global _store
    _store = {
        "funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "order_history": [],
        "order_id_counter": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    if not _store:
        _init()
    _store[key] = value


def get_value(key, default=None):
    """Return the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    if not _store:
        _init()
    return _store.get(key, default)
