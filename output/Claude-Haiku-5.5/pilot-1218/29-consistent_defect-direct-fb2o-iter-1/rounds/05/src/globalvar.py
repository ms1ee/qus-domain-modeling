"""Process-wide key/value store acting as the system's global variable table.

Keys used by the simulator:
    funds            -- integer system funds (may go negative)
    riders           -- list[Rider] of active riders
    rider_id_counter -- last issued rider id
    running          -- boolean main-loop flag
    tick             -- current simulated time (units of ticks)
    orders           -- list[Order] of every order created so far
    order_counter    -- last issued order id
    config           -- dict of system parameters (see constants.DEFAULT_CONFIG)
"""

import copy

from constants import DEFAULT_CONFIG

_global_dict = {}


def _init():
    """Reset the global table to its default values.

    The dictionary object itself is kept so that modules holding a reference
    to the table remain valid.
    """
    _global_dict.clear()
    _global_dict["funds"] = DEFAULT_CONFIG["initial_funds"]
    _global_dict["riders"] = []
    _global_dict["rider_id_counter"] = 0
    _global_dict["running"] = True
    _global_dict["tick"] = 0
    _global_dict["orders"] = []
    _global_dict["order_counter"] = 0
    _global_dict["config"] = copy.deepcopy(DEFAULT_CONFIG)


def set_value(key, value):
    """Store ``value`` under ``key`` in the global table.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
