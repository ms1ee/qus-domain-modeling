"""Global variable store shared by the simulator modules.

The store is a simple dictionary. Keys used by the program include:
``riders`` (list of Rider), ``rider_id_counter`` (int), ``running`` (bool),
``funds`` (int), ``tick`` (int) and ``orders`` (list of Order).
"""

_store = {}


def _init():
    """Reset the global store to its default values."""
    _store.clear()
    _store.update({
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "funds": 0,
        "tick": 0,
        "orders": [],
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key):
    """Return the value stored under ``key``, or None if it is not set.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value or None.
    """
    return _store.get(key)


_init()
