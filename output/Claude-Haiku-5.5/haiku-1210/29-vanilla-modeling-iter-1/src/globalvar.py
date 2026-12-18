"""Process-wide variable store shared by the simulator modules.

Keys used by the program:
    "riders"  -> list of Rider objects (shared with SystemManager)
    "orders"  -> list of Order objects
    "tick"    -> current simulated time (int)
    "config"  -> dict of system parameters
"""

_global_dict = {}


def _init():
    """Reset the global store to its default empty state."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "tick": 0,
        "config": {},
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
