"""Process-wide global variable storage.

This module keeps a single dictionary of shared simulation state, such as the
rider list, the funds balance, the simulated clock and the order list. Other
modules read and write values through :func:`get_value` and :func:`set_value`.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to its default values.

    Defaults:
        riders: empty list of Rider objects.
        rider_id_counter: 0, used to generate unique rider IDs.
        funds: 0 (overridden by the system configuration at startup).
        running: True, controls the main loop.
        tick: 0, the simulated time unit counter.
        orders: empty list of Order objects.
        order_id_counter: 0, used to generate unique order IDs.
        config: empty dict, filled with system parameters at startup.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_id_counter": 0,
        "config": {},
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: The global variable name.
        value: The value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under the given key.

    Args:
        key: The global variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
