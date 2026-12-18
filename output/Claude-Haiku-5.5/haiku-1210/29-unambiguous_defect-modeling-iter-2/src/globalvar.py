"""Process-wide key/value store for shared simulation state.

Keys used by the system:
    "riders": list[Rider]        - all riders currently managed
    "orders": list[Order]        - every order created in this run
    "simulated_time": int        - current tick
"""

_global_dict = {}


def _init():
    """Reset the global store and create the default keys."""
    _global_dict.clear()
    _global_dict["riders"] = []
    _global_dict["orders"] = []
    _global_dict["simulated_time"] = 0


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Retrieve a global value.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
