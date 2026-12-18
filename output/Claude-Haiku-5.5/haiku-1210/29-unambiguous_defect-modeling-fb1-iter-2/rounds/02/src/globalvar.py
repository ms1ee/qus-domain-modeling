"""Process-wide key/value store shared by the simulator modules.

The store holds system-level values such as the fund balance, the rider list,
the rider ID counter, the running flag and the simulated tick counter.
"""

_global_dict = {}


def _init():
    """Reset the global store and create the default empty rider list.

    Called once by ``system.init_system`` at startup.
    """
    global _global_dict
    _global_dict = {"riders": []}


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
        default: Value returned when the key is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
