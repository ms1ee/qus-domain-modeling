"""Global variable store shared by all dispatch system modules.

Keys used across the program:
    funds (int), riders (list[Rider]), rider_id_counter (int),
    running (bool), tick (int), orders (list[Order]),
    order_id_counter (int), config (dict of system parameters).
"""

DEFAULT_CONFIG = {
    "initial_funds": 5000,
    "recruit_cost": 800,
    "max_riders": 20,
    "max_orders_per_rider": 2,
    "rider_speed": 10,
    "delivery_fee": 200,
}

_store = {}


def _init():
    """Reset every global variable to its startup default value."""
    global _store
    _store = {
        "funds": DEFAULT_CONFIG["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_id_counter": 0,
        "config": dict(DEFAULT_CONFIG),
    }


def set_value(key, value):
    """Store a value under the given global key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _store.get(key, default)


_init()
