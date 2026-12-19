"""Global variable store shared by the simulator modules.

The store holds the system funds, the rider list, the rider ID counter,
the running flag, the simulated clock, the order records and the runtime
parameters.
"""

import copy

import config

_global_dict = {}


def _init():
    """(Re)initialise every global variable to its startup value.

    Funds start at the configured initial amount, the rider list is empty,
    the rider ID counter is 0, the running flag is True and the simulated
    clock starts at tick 0.
    """
    global _global_dict
    params = copy.deepcopy(config.DEFAULT_PARAMS)
    _global_dict = {
        "funds": params["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "params": params,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
