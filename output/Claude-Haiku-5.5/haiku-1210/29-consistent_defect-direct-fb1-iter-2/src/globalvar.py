"""Process-wide variable storage shared by the dispatch modules.

Keys used by the system:
    funds, riders, rider_id_counter, running, tick, orders,
    pending_orders, order_counter, config
"""

_global_dict = {}


def _init():
    """Reset the global store to the default system values.

    Sets system funds to 1000, an empty rider list, the rider ID counter to 0,
    the running flag to True, and the simulated clock to tick 0.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
        "order_counter": 0,
        "config": {},
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under ``key``, or None if it is not set.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value or None.
    """
    return _global_dict.get(key)


_init()
