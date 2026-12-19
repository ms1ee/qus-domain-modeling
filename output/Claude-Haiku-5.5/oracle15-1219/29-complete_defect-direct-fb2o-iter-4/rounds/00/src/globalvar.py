"""Global variable store used to share system-wide state between modules.

The store is a simple module-level dictionary. Keys used by the program:

    funds            -- integer system funds (may be negative)
    riders           -- list[Rider] of active riders
    rider_id_counter -- last issued rider ID
    running          -- boolean main-loop control flag
    current_tick     -- simulated time (one unit per tick)
"""

import logging

logger = logging.getLogger(__name__)

_global_dict = {}


def _init():
    """Initialise the global variable table with default values.

    Existing values are discarded. This must be called once at startup
    before any other module reads or writes global state.
    """
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "current_tick": 0,
    }
    logger.debug("Global variable table initialised")


def set_value(key, value):
    """Store ``value`` under ``key`` in the global table.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
