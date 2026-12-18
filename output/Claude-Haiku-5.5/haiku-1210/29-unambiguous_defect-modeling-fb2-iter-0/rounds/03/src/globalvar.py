"""Process-wide key/value storage for shared simulation state.

Keys used by the program:
    "riders"          -> list[Rider]: all riders currently in service.
    "simulated_time"  -> int: current simulation tick.
    "system"          -> SystemManager: the active system manager.
"""

import logging

logger = logging.getLogger(__name__)

_global_dict = {}


def _init():
    """Reset the global storage to its default values.

    Creates an empty rider list, starts the simulated clock at zero and marks
    the system as running.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "simulated_time": 0,
        "running_state": True,
    }
    logger.debug("Global variables initialised")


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
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


# Populate defaults so the module is usable even before init_system() runs.
_init()
