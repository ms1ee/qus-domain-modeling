"""Process-wide key/value store acting as the global variable layer.

Keys used by the system:
    "riders"            list[Rider]  active rider list (dynamic, CRUD)
    "orders"            list[Order]  order history (all orders ever created)
    "pending_orders"    list[Order]  orders waiting for an available rider
    "funds"             int          system funds (may be negative)
    "rider_id_counter"  int          last issued rider id
    "running"           bool         main-loop control flag
    "tick"              int          simulated time
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "pending_orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
    }


def set_value(key, value):
    """Store value under key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under key, or default if absent.

    Args:
        key: Name of the global variable.
        default: Value returned when key is not set.

    Returns:
        The stored value or default.
    """
    return _global_dict.get(key, default)


def add_value(key, delta):
    """Add delta to a numeric global variable.

    Args:
        key: Name of the numeric global variable (missing keys count as 0).
        delta: Amount to add (may be negative).

    Returns:
        The new value.
    """
    new_value = _global_dict.get(key, 0) + delta
    _global_dict[key] = new_value
    return new_value


_init()
