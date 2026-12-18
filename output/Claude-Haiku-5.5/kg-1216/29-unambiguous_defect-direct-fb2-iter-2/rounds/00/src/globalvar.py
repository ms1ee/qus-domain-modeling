"""Global variable store shared across the dispatch system.

Keys used by the system:
    "riders"            list[Rider]   active riders
    "orders"            list[Order]   all orders created in this session
    "funds"             int           system fund balance (may be negative)
    "rider_id_counter"  int           last issued rider ID
    "running"           bool          main loop control flag
    "tick"              int           current simulated time
"""

import config

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Called automatically when the module is imported and again by
    system.init_system().
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": config.INITIAL_FUNDS,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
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
        default: Value returned when the key is absent.

    Returns:
        The stored value, or default if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
