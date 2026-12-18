"""Process-wide key/value store for shared simulation state.

The store holds the rider list, the rider and order ID counters, system
funds, the simulated tick counter, the running flag and the active
configuration. Call ``_init()`` to reset every value to its default.
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    The rider list starts empty, the ID counters start at 0, the system
    is marked as running and the simulated tick starts at 0.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "order_counter": 0,
        "funds": 0,
        "tick": 0,
        "running": True,
        "config": None,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (e.g. ``"riders"``).
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
