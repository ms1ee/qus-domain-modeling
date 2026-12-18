"""Global variable store shared across the dispatch simulator.

The store is a simple module-level dictionary. Call ``_init()`` to reset it to
the default values, ``set_value()`` to write a key and ``get_value()`` to read
one. The key ``"riders"`` holds the live list of ``Rider`` objects.
"""

import logging

logger = logging.getLogger(__name__)

_global_dict = {}


def _init():
    """Reset all global variables to their default values.

    Defaults:
        funds: 1000 (system funds)
        riders: [] (list of Rider objects)
        rider_id_counter: 0 (last issued rider id)
        running_state: True (main loop control flag)
        simulated_time: 0 (current tick)
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running_state": True,
        "simulated_time": 0,
    }
    logger.debug("Global variables initialised")


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under the given key.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
