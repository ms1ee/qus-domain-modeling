"""Global variable storage shared by the food delivery dispatch simulator.

The store is a simple module-level dictionary. Call ``_init()`` to reset all
values to their startup defaults. Other modules read and write values through
``set_value`` and ``get_value``. The key ``"riders"`` holds the ``list[Rider]``.
"""

_global_vars = {}


def _init():
    """Reset the global variable store to its initial startup values.

    Initial values:
        riders: empty list of Rider objects.
        rider_id_counter: 0, used to generate unique rider IDs.
        order_counter: 0, used to generate unique order IDs.
        orders: empty list of every Order created (history).
        pending_orders: empty list of orders waiting for a rider.
        funds: 0 (overwritten by the system manager on startup).
        running: True, controls the main loop.
        tick: 0, simulated time in ticks.
        config: empty dict, replaced by the system manager.
    """
    global _global_vars
    _global_vars = {
        "riders": [],
        "rider_id_counter": 0,
        "order_counter": 0,
        "orders": [],
        "pending_orders": [],
        "funds": 0,
        "running": True,
        "tick": 0,
        "config": {},
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key, default=None):
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_vars.get(key, default)


def next_counter(key):
    """Increment an integer counter stored in the global store and return it.

    Args:
        key: Name of the counter variable.

    Returns:
        The new counter value (starting from 1).
    """
    value = int(_global_vars.get(key, 0)) + 1
    _global_vars[key] = value
    return value


_init()
