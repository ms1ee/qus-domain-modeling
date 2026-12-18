"""Process-wide variable store shared by the dispatch simulator.

Values are kept in a module-level dictionary so that any module can access
global state such as system funds, the rider list and simulated time.
"""

import config

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Called by ``system.init_system`` and once when this module is imported.
    The rider list is stored under the key ``"riders"``.
    """
    global _global_dict
    _global_dict = {
        "funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running_state": True,
        "simulated_time": 0,
        "pending_orders": [],
        "orders": [],
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under the given key.

    Args:
        key (str): Name of the global variable.

    Returns:
        The stored value, or None if the key does not exist.
    """
    return _global_dict.get(key)


_init()
