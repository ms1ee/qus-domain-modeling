"""Process-wide key/value store for shared simulation state.

Keys used by the program:
    "funds"            int               system funds
    "rider_id_counter" int               last assigned rider id
    "is_running"       bool              main loop control flag
    "current_time"     int               simulated tick counter
    "riders"           list[Rider]       dynamic rider list
    "system"           SystemManager     the running system instance
"""

_global_dict = {}


def _init():
    """(Re)initialise the global store with the default system values."""
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "rider_id_counter": 0,
        "is_running": True,
        "current_time": 0,
        "riders": [],
        "system": None,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the global variable.
        value: Any value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
