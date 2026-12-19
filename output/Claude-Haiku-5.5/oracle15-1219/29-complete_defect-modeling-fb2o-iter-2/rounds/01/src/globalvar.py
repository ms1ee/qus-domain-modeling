"""Process-wide storage for shared simulator state.

The dispatch system keeps its shared data (rider list, order history,
simulated clock, active configuration) in a single dictionary so that
independent modules can access it without creating circular imports.
"""

_global_dict = None


def _init():
    """(Re)initialise the global store with default values.

    Returns:
        dict: The freshly created global dictionary.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "completed_orders": [],
        "simulated_time": 0,
        "config": None,
    }
    return _global_dict


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key (str): Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    if _global_dict is None:
        _init()
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the global variable stored under ``key``.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    if _global_dict is None:
        _init()
    return _global_dict.get(key, default)
