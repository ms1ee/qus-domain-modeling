"""Process-wide global variable store.

The store is a simple dictionary that other modules read and write through
``set_value`` and ``get_value``. Key ``"riders"`` holds ``list[Rider]``.
"""

_global_vars = {}


def _init():
    """Reset the global variable table to its default values.

    Keys:
        riders: Dynamic list of Rider objects.
        funds: Integer system funds (may be negative).
        rider_id_counter: Auto-incrementing counter used to assign rider IDs.
        running: Boolean controlling the main loop.
        tick: Current simulated time (number of ticks elapsed).
        orders: List of every Order created during this run.
        order_counter: Auto-incrementing counter used to assign order IDs.
    """
    global _global_vars
    _global_vars = {
        "riders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_counter": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_vars[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_vars.get(key, default)


_init()
