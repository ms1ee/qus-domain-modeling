"""Global variable store shared by the simulator modules.

The store is a module-level dictionary. ``_init()`` resets every value to its
default. ``set_value`` and ``get_value`` access values by key. For example,
the key ``"riders"`` holds the list of :class:`rider.Rider` objects.
"""

import copy
import logging

logger = logging.getLogger(__name__)

_DEFAULTS = {
    "funds": 0,
    "riders": [],
    "rider_id_counter": 0,
    "order_id_counter": 0,
    "is_running": True,
    "current_tick": 0,
    "config": {},
}

_global_dict = {}


def _init():
    """Reset the global variable store to its default values.

    Returns:
        None
    """
    global _global_dict
    _global_dict = copy.deepcopy(_DEFAULTS)
    logger.debug("Global variables initialised")


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.

    Returns:
        None
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Retrieve a global variable.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


def next_id(key):
    """Increment an integer counter stored in the global store.

    Args:
        key (str): Name of the counter variable.

    Returns:
        int: The new counter value (starting from 1).
    """
    value = int(_global_dict.get(key, 0)) + 1
    _global_dict[key] = value
    return value


_init()
