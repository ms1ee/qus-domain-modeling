"""Process-wide key/value store shared by the simulator modules.

Well-known keys:
    funds (int), riders (list[Rider]), rider_id_counter (int),
    running (bool), tick (int), orders (list[Order]), order_counter (int).
"""

_global_dict = {}


def _init():
    """Create a fresh, empty global variable store."""
    global _global_dict
    _global_dict = {}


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
