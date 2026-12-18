"""Global variable store shared by all simulator modules.

Keys used by the program:
    "system_funds"      -> int, may be negative
    "riders"            -> list[Rider]
    "rider_id_counter"  -> int, last issued rider id
    "running"           -> bool, controls the main loop
    "tick"              -> int, simulated time
    "orders"            -> list[Order], every order created in this session
"""

_global_dict = {}


def _init():
    """Reset the global variable store to an empty state."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Variable name.
        value: Any value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Fetch a value from the global store.

    Args:
        key: Variable name.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
