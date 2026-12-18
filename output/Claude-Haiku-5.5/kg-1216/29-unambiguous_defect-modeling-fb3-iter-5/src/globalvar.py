"""Global variable store shared by all simulator modules.

The store is a simple module-level dictionary.  Values are accessed through
``set_value`` and ``get_value`` so that callers never touch the dictionary
directly.  The key ``"riders"`` holds the ``list[Rider]`` of active riders.
"""

import constants

_store = {}


def _init():
    """(Re)initialise the global store with default system values."""
    global _store
    _store = {
        "funds": constants.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "simulated_time": 0,
        "recruitment_cost": constants.RECRUITMENT_COST,
        "max_riders": constants.MAX_RIDERS,
        "rider_speed": constants.DEFAULT_RIDER_SPEED,
        "max_orders_per_rider": constants.MAX_ORDERS_PER_RIDER,
        "load_penalty": constants.LOAD_PENALTY,
        "delivery_fee": constants.DELIVERY_FEE,
        "orders": [],
    }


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
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when absent.
    """
    return _store.get(key, default)


_init()
