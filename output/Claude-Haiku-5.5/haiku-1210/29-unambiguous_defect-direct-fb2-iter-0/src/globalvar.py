"""Process-wide key/value store used as the simulator's global state.

Keys used by the program:
    "riders"         list[Rider]  - all riders currently on duty
    "orders"         list[Order]  - every order created in this session
    "funds"          int          - system funds (may become negative)
    "rider_id_counter" int        - last issued rider id
    "running"        bool         - main loop control flag
    "tick"           int          - current simulated time
"""

_global_dict = {}


def _init():
    """Reset the global store to its default contents.

    The ``riders`` key is initialised to an empty list of Rider objects.
    """
    global _global_dict
    _global_dict = {"riders": []}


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
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
