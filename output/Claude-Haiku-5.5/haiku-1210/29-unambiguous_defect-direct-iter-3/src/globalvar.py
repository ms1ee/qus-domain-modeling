"""Global variable store shared across the dispatch system.

Call :func:`_init` to reset every value to its startup default. The store
is initialised automatically when the module is first imported.
"""

import config

_global_dict = {}


def _init():
    """Reset the global store to its initial system values.

    Initial values:
        funds: starting balance from configuration.
        riders: empty list of Rider objects.
        rider_id_counter: 0, so the first rider receives ID 1.
        running: True, controls the main loop.
        tick: 0, the simulated time.
        orders: empty list of Order objects.
        order_counter: 0, used to generate unique order IDs.
    """
    global _global_dict
    _global_dict = {
        "funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_counter": 0,
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable (e.g. ``"riders"``).
        value: Any value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
