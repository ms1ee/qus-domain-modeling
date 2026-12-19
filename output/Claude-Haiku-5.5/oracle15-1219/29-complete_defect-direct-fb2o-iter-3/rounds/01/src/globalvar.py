"""Global variable storage for the dispatch simulator.

Keys used by the system:
    "riders"            -- list of Rider objects
    "rider_id_counter"  -- last assigned rider ID
    "running"           -- boolean main-loop control flag
    "funds"             -- integer system funds (may be negative)
    "time"              -- current simulated tick
    "orders"            -- list of all Order objects (history)
"""

_store = {}


def _init():
    """Reset the global store to its default values.

    Returns:
        None
    """
    _store.clear()
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["funds"] = 0
    _store["time"] = 0
    _store["orders"] = []


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Global variable name.
        value: Value to store.

    Returns:
        None
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under the given key.

    Args:
        key: Global variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
