"""Process-wide global variable store.

The store holds the shared system state (funds, riders, orders, tick counter,
running flag). Access it through :func:`set_value` and :func:`get_value`.
"""

import config

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Sets system funds, an empty rider list, the rider ID counter, the order
    list and counter, the running flag and the simulated tick counter.
    """
    global _global_dict
    _global_dict = {
        "funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "order_counter": 0,
        "orders": [],
        "running": True,
        "tick": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable (e.g. ``"riders"``).
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
