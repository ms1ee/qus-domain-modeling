"""Process-wide variable store used to share state between modules.

Keys used by the program:
    system_funds    (int)            current system fund balance
    riders          (list[Rider])    dynamic rider list
    rider_id_counter(int)            auto-increment counter for rider IDs
    system_running  (bool)           main loop control flag
    tick            (int)            current simulation tick
    orders          (list[Order])    all orders created in this session
"""

import config

_global_vars = {}


def _init():
    """Reset the global store to its default values."""
    global _global_vars
    _global_vars = {
        "system_funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "system_running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_vars[key] = value


def get_value(key):
    """Return the value stored under ``key`` or None if it does not exist.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or None.
    """
    return _global_vars.get(key)


_init()
