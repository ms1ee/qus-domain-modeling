"""Global variable store shared by all simulator modules.

Values are kept in a module-level dictionary. ``_init()`` resets the store to
its default state: an empty rider list, a zero rider ID counter, the running
flag set to True, and empty order containers.
"""

_global_dict = {}


def _init():
    """Reset the global variable table to its default values."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "funds": 0,
        "orders": [],
        "active_orders": [],
        "pending_orders": [],
        "current_tick": 0,
        "config": {},
        "system": None,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
