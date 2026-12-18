"""Process-wide global variable store used by the simulator.

Keys used by the program:
    "riders"            list[Rider]   all active riders
    "rider_id_counter"  int           last assigned rider ID
    "funds"             int           system fund balance (may be negative)
    "running"           bool          main loop control flag
    "tick"              int           current simulated time
    "orders"            list[Order]   every order created in this session
    "pending_orders"    list[Order]   orders waiting for a rider
"""

_global_dict = {}


def _init():
    """Reset the global variable store to an empty state."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)
