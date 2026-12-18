"""Process-wide global variable storage.

The module keeps a single dictionary that other modules use to share state,
such as the rider list (``"riders"``), system funds, and the simulation tick.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to an empty dictionary.

    Called once at system startup by :func:`system.init_system`.
    """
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
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)
