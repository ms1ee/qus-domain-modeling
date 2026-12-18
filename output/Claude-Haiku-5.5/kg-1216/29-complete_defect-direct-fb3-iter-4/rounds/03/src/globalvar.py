"""Global variable store shared by the dispatch system modules.

The store is a simple module-level dictionary. ``_init()`` resets it to
the initial values expected by the rest of the program. The key
``"riders"`` holds a ``list[Rider]``.
"""

_store = {}


def _init():
    """Reset the global store to its initial values.

    Initial values:
        riders: empty list
        rider_id_counter: 0
        funds: 0
        running: True
        tick: 0
        orders: empty list (order history)
    """
    global _store
    _store = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Variable name.
        value: Value to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Retrieve a stored value.

    Args:
        key (str): Variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
