"""Global variable storage for the dispatch system.

Keys used by the system:
    funds, running_state, rider_id_counter, riders (list[Rider]),
    orders (list[Order]), order_id_counter, current_time, system (SystemManager)
"""

import config

_store = {}


def _init():
    """Reset all global variables to their startup defaults.

    The dictionary object is cleared and refilled so that previously obtained
    references remain valid module-wide.
    """
    _store.clear()
    _store.update({
        "funds": config.INITIAL_FUNDS,
        "running_state": True,
        "rider_id_counter": 0,
        "riders": [],
        "orders": [],
        "order_id_counter": 0,
        "current_time": 0,
    })


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key`` or ``default`` if missing.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value or the default.
    """
    return _store.get(key, default)


_init()
