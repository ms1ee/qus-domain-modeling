"""Process-wide key/value store for shared system state.

The store holds the global variables of the simulator:

* ``funds``: system funds (int, may be negative).
* ``riders``: dynamic list of Rider objects.
* ``rider_id_counter``: auto-incrementing counter used to create unique rider IDs.
* ``order_id_counter``: auto-incrementing counter used to create unique order IDs.
* ``is_running``: boolean controlling the main loop.
* ``current_tick``: simulated time (int, one unit per tick).
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values."""
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value.

    Raises:
        KeyError: If the key has never been set.
    """
    return _global_dict[key]


_init()
