"""Process-wide key/value store for shared simulation state.

The store holds the system funds, the rider list (key ``"riders"``), the
order registry, the rider ID counter, the running flag and the simulated tick.
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Defaults:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        running: True
        tick: 0
        orders: empty list
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
