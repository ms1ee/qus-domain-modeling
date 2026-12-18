"""Process-wide key/value store for shared simulation state.

Keys used by the program:
    "riders"            list[Rider]  riders currently employed by the system
    "orders"            list[Order]  every order created in this session
    "pending_orders"    list[Order]  orders waiting for a rider
    "funds"             int          system funds (may become negative)
    "rider_id_counter"  int          last issued rider id
    "running"           bool         main loop control flag
    "tick"              int          simulated time, in ticks
"""

_store = {}


def _init():
    """Reset the global store to its default values."""
    _store.clear()
    _store.update({
        "riders": [],
        "orders": [],
        "pending_orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
