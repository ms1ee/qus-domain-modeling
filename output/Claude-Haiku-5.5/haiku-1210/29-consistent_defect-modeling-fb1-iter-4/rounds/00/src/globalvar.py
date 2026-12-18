"""Global variable storage shared across the simulator modules.

The storage is a simple module-level dictionary.  ``_init()`` resets it to
the default values used at system startup.
"""

import logging

LOGGER = logging.getLogger(__name__)

_global_dict = {}


def _init():
    """Reset the global variable dictionary to its default values.

    Default keys:
        funds: Initial system funds (1000).
        rider_id_counter: Auto-increment counter for rider IDs (0).
        running_state: Main loop control flag (True).
        current_tick: Simulated time in ticks (0).
        riders: Dynamic list of Rider objects (empty).
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "rider_id_counter": 0,
        "running_state": True,
        "current_tick": 0,
        "riders": [],
    }
    LOGGER.debug("Global variables initialised")


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
