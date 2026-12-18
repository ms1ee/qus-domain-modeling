"""Process-wide key/value store for the food delivery dispatch simulator.

The store holds the system funds, the rider list (key ``"riders"``), the
rider ID counter, the running flag, the simulated clock (``"tick"``), the
order history and the configurable system parameters (``"config"``).
"""

import copy

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 200,
    "max_riders": 10,
    "delivery_fee": 60,
    "rider_speed": 10,
    "load_penalty": 150,
}

_global_dict = {}


def _init():
    """Reset the global store to its startup defaults.

    Sets system funds, an empty rider list, the rider ID counter to 0, the
    running state to True, the simulated tick to 0 and an empty order list.
    """
    global _global_dict
    _global_dict = {
        "funds": DEFAULT_CONFIG["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_counter": 0,
        "config": copy.deepcopy(DEFAULT_CONFIG),
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when absent.
    """
    return _global_dict.get(key, default)


_init()
