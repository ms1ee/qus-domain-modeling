"""Process-wide key/value store shared by the dispatch modules.

Well-known keys:
    "funds"            int, system funds (may be negative)
    "riders"           list[Rider], dynamic rider roster
    "rider_id_counter" int, last issued rider id
    "running"          bool, main loop control
    "orders"           list[Order], order history
    "order_id_counter" int, last issued order id
    "tick"             int, simulated time (one tick = one time unit)
"""

_global_dict = {}


def _init():
    """Reset the global store to its default state."""
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "orders": [],
        "order_id_counter": 0,
        "tick": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Any Python object.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
