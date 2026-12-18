"""Process-wide key/value store for shared simulation state.

Keys used by the program:
    "funds"            int, system funds (may go negative)
    "riders"           list[Rider], dynamic rider roster
    "rider_id_counter" int, last issued rider id
    "running"          bool, main loop control flag
    "tick"             int, simulated time
    "orders"           list[Order], order history
"""

_global_dict = {}


def _init():
    """Reset the global store to an empty state."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the value.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under ``key``, or None when it is missing.

    Args:
        key: Identifier used with :func:`set_value`.

    Returns:
        The stored object or None.
    """
    return _global_dict.get(key)
