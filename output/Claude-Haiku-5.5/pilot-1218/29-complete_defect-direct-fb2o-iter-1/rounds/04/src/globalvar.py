"""Process-wide key/value store used as the system's global variable table.

Keys used across the program:
    "riders"            list[Rider]   active riders
    "rider_id_counter"  int           last assigned rider id
    "running"           bool          main loop control flag
    "funds"             int           system fund balance (may be negative)
    "tick"              int           simulated time, one unit per tick
    "orders"            list[Order]   every order created in this session
    "config"            dict          effective system parameters
"""

_global_dict = {}


def _init():
    """Reset the store and install default values for every core key."""
    _global_dict.clear()
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("funds", 0)
    set_value("tick", 0)
    set_value("orders", [])
    set_value("config", {})


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
