"""Process-wide variable store shared by all simulator modules.

Keys used by the simulator:
    config            dict of system parameters (see DEFAULT_CONFIG)
    riders            list[Rider] of currently active riders
    orders            list[Order] containing the full order history
    pending_orders    list[Order] waiting for an available rider
    funds             int, may be negative
    rider_id_counter  int, auto-incrementing rider identifier source
    order_id_counter  int, auto-incrementing order identifier source
    is_running        bool, controls the main execution loop
    tick              int, current simulated time (one tick per loop iteration)
"""

import copy
import logging

logger = logging.getLogger("dispatch.globalvar")

DEFAULT_CONFIG = {
    "map_size": 800,
    "cell_size": 100,
    "grid_dimension": 8,
    "coord_min": 0,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "starting_funds": 300,
    "order_fee": 100,
    "rider_pay": 20,
    "rider_speed": 10,
    "spawn_x": 400,
    "spawn_y": 400,
    "load_penalty": 200,
}

_global_dict = {}


def _init():
    """Reset every global variable to its startup value.

    The rider list starts empty, the rider ID counter starts at 0, the
    system is running, and the simulated time starts at tick 0.
    """
    global _global_dict
    _global_dict = {
        "config": copy.deepcopy(DEFAULT_CONFIG),
        "riders": [],
        "orders": [],
        "pending_orders": [],
        "funds": DEFAULT_CONFIG["starting_funds"],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "is_running": True,
        "tick": 0,
    }
    logger.debug("Global variables initialized")


def set_value(key, value):
    """Store a value under the given global key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under the given global key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
