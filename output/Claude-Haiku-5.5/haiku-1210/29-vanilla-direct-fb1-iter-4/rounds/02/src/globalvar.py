"""Process-wide key/value store for shared simulation state.

Keys used by the system:
    funds (int), riders (list[Rider]), rider_id_counter (int),
    running (bool), time (int tick), order_counter (int),
    orders (list[Order]), pending_orders (list[Order]).
"""

import config

_global_dict = {}


def _init():
    """(Re)initialise all global variables to their start-up values."""
    global _global_dict
    _global_dict = {
        "funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "order_counter": 0,
        "orders": [],
        "pending_orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key`` or ``default`` if absent.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
