"""Process-wide key/value store used as the global variable container.

Well-known keys:
    "riders"            list[Rider]   active rider list
    "orders"            list[Order]   every order created in this session
    "funds"             int           system funds (may be negative)
    "rider_id_counter"  int           last issued rider ID
    "running"           bool          main loop control flag
    "time"              int           simulated tick counter
    "grid"              dict          grid map description
"""

_store = {}


def _init():
    """Reset the global store to its default layout."""
    _store.clear()
    _store["riders"] = []
    _store["orders"] = []
    _store["funds"] = 0
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["time"] = 0
    _store["grid"] = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Value to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
