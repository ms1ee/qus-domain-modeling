"""Global variable store shared by the dispatch system modules.

The store is a simple module-level dictionary. ``_init`` resets it to the
default values, ``set_value`` and ``get_value`` read and write entries.

Well-known keys:
    riders            -- list[Rider] of active riders
    rider_id_counter  -- last rider ID handed out
    system_running    -- main loop control flag
    funds             -- system fund balance (int, may be negative)
    tick              -- simulated time (int)
    orders            -- list[Order] of every order ever created
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Called once at startup (and again if the system is re-initialised).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "system_running": True,
        "funds": 0,
        "tick": 0,
        "orders": [],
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
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
