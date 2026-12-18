"""Process-wide global variable store.

The store is a simple dictionary that is shared by all modules of the
simulator. It holds the rider list (key ``"riders"``), the funds balance,
the rider ID counter, the simulated tick, the order history and the
running flag used by the main loop.
"""

_global_dict = {}


def _init():
    """Reset the global variable table to its initial, empty state.

    The rider list under the key ``"riders"`` is always present after
    initialisation so that other modules can rely on it.
    """
    global _global_dict
    _global_dict = {"riders": []}


def set_value(key, value):
    """Store ``value`` under ``key`` in the global table.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` has not been set.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
