"""Global variable storage shared across the dispatch simulator.

The module keeps a single dictionary of named values. Other modules use
``set_value`` and ``get_value`` instead of importing each other's state.
Recognised keys include ``"riders"`` (list of Rider objects), ``"funds"``,
``"rider_id_counter"``, ``"running"``, ``"tick"``, ``"orders"`` and
``"config"``.
"""

_global_dict = {}


def _init():
    """Reset the global variable table to its default contents.

    The rider list starts empty, the rider ID counter starts at 0, the
    system is marked as running and the simulated clock starts at tick 0.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "funds": 0,
        "tick": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store a value under the given key.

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
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
