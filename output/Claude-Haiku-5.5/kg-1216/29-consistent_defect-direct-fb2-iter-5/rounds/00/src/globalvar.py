"""Process-wide key/value store used by the dispatch simulator.

The store holds the shared simulation state: system funds, the rider list
(key ``"riders"``), the rider ID counter, the running flag, the simulated
tick counter and the list of all orders created during the session.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to its default values.

    Defaults:
        system_funds: 1000
        riders: empty list
        rider_id_counter: 0
        running: True
        tick: 0
        orders: empty list
    """
    global _global_dict
    _global_dict = {
        "system_funds": 1000,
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
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


# Make sure the store is usable even if _init() is never called explicitly.
_init()
