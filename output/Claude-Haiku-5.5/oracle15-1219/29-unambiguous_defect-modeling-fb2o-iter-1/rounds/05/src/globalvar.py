"""Process-wide key/value store used to share state between modules.

Keys used by the program:
    "funds"            int, system funds (may be negative)
    "riders"           list[Rider], active riders
    "rider_id_counter" int, last issued rider ID
    "running"          bool, main loop control flag
    "tick"             int, current simulated time
    "orders"           list[Order], every order created in this session
    "system"           SystemManager instance
"""

_global_dict = {}


def _init():
    """Reset every global variable to its default value."""
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "system": None,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
