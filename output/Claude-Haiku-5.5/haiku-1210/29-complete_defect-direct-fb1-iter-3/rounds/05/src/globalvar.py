"""Process-wide key/value store used as the simulator's global state.

Keys used by the program:
    riders (list[Rider]), rider_id_counter (int), running (bool),
    funds (int), tick (int), orders (list[Order]),
    pending_orders (list[Order]), order_id_counter (int),
    config (dict).
"""

DEFAULT_CONFIG = {
    "recruit_threshold": 300,
    "order_base_fee": 50,
    "fee_per_cell": 10,
    "rider_speed": 50,
}

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    The ``config`` entry is always populated with the default parameters so
    that any module reading it works without a prior ``init_system()`` call.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "funds": 0,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
        "order_id_counter": 0,
        "config": dict(DEFAULT_CONFIG),
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is absent.
    """
    return _global_dict.get(key, default)


def next_id(key):
    """Increment the integer counter stored under ``key`` and return it.

    Args:
        key: Name of the counter variable.

    Returns:
        The new counter value (starting from 1).
    """
    value = _global_dict.get(key, 0) + 1
    _global_dict[key] = value
    return value


_init()
