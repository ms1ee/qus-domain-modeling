"""Process-wide key/value store shared between simulation modules.

The ``riders`` key holds the live list of :class:`rider.Rider` objects and
the ``tick`` key holds the current simulated time.
"""

_global_dict = {}


def _init():
    """Reset the global store and install the default keys.

    Returns:
        None
    """
    global _global_dict
    _global_dict = {"riders": [], "tick": 0}


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.

    Returns:
        None
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Fetch a global value.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
