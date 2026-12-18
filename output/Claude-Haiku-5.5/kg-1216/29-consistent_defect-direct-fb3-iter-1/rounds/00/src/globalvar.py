"""Process-wide global variable store.

The store is a module-level dictionary. ``_init`` resets it to its default
values and is invoked automatically when this module is imported.

Keys used by the program:
    funds (int): system funds; may become negative.
    riders (list[Rider]): dynamic list of active riders.
    rider_id_counter (int): last rider ID issued.
    running (bool): controls the main command loop.
    tick (int): simulated time, one unit per tick.
    orders (list[Order]): every order created in this session.
    params (dict): tunable system parameters.
"""

from copy import deepcopy

DEFAULT_PARAMS = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}

_global_dict = {}


def _init():
    """Reset every global variable to its default value."""
    global _global_dict
    _global_dict = {
        "funds": DEFAULT_PARAMS["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "params": deepcopy(DEFAULT_PARAMS),
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
