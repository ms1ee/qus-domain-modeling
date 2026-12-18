"""Global variable store shared by the dispatch system modules.

Keys used by the system:
    funds            -- integer system funds (may be negative)
    riders           -- list of Rider objects
    rider_id_counter -- last rider ID handed out
    running          -- main loop control flag
    tick             -- current simulated time
    orders           -- list of every Order created (history)
    pending_orders   -- orders waiting for a rider
    config           -- configuration dictionary loaded from config.json
"""

_store = {}


def _init():
    """Reset the global store to its default values."""
    _store.clear()
    _store.update({
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


# Make the store usable even if init_system() has not been called yet.
_init()
