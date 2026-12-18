"""Global variable store shared by all modules of the dispatch system.

Usage:
    set_value("riders", [])
    riders = get_value("riders")

Keys used by the system:
    "funds"            -- integer system funds (may be negative)
    "riders"           -- list[Rider]
    "rider_id_counter" -- last issued rider ID
    "running"          -- boolean controlling the main loop
    "time"             -- current simulated tick
    "orders"           -- list[Order] of all orders (history)
    "pending_orders"   -- list[Order] waiting for a rider
"""

import logging

from config import CONFIG

logger = logging.getLogger(__name__)

_global_dict = {}


def _init():
    """Reset all global variables to their start-up defaults.

    Initial values: funds from configuration (1000), an empty rider list,
    rider ID counter 0, running state True, tick 0, and empty order lists.
    """
    _global_dict.clear()
    _global_dict.update({
        "funds": CONFIG["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
    })
    logger.debug("Global variables initialised.")


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or None if the key has never been set.
    """
    return _global_dict.get(key)
