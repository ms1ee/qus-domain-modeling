"""Global variable store used by the dispatch system.

Keys used by the system:
    riders            list[Rider] - dynamic rider list
    rider_id_counter  int         - auto-incrementing rider ID source
    running           bool        - main loop control flag
    tick              int         - simulated time
    funds             int         - system fund balance (may be negative)
    orders            list[Order] - full order history
"""

_store = {}


def _init():
    """Reset the global store to its default values."""
    _store.clear()
    _store.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "funds": 0,
            "orders": [],
        }
    )


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Global variable name.
        value: Value to store.
    """
    _store[key] = value


def get_value(key):
    """Return the value stored under a key.

    Args:
        key: Global variable name.

    Returns:
        The stored value, or None if the key does not exist.
    """
    return _store.get(key)


_init()
