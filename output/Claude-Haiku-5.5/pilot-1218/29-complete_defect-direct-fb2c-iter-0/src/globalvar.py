"""Process-wide key/value store shared by all simulator modules.

Keys used by the program:
    "riders"            list[Rider]   active riders
    "rider_id_counter"  int           last rider ID handed out
    "funds"             int           system funds (may be negative)
    "running"           bool          main loop control flag
    "tick"              int           current simulated time
    "orders"            list[Order]   active (not yet completed) orders
    "order_counter"     int           last order ID handed out
    "order_history"     list[dict]    summaries of completed orders
"""

_global_dict = None


def _init():
    """Initialize (or reset) all global variables to their startup values.

    Returns:
        None
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_counter": 0,
        "order_history": [],
    }


def _ensure():
    """Initialize the global dictionary lazily if it has not been created yet."""
    if _global_dict is None:
        _init()


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.

    Returns:
        None
    """
    _ensure()
    _global_dict[key] = value


def get_value(key, default=None):
    """Fetch a global variable.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    _ensure()
    return _global_dict.get(key, default)
