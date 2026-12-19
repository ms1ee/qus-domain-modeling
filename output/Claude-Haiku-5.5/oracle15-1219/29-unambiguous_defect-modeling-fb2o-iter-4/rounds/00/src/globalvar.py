"""Process-wide key/value store for shared simulation state.

Keys used by the program:
    funds, riders (list of Rider), rider_id_counter, is_running,
    current_tick, system (SystemManager).
"""

import config

_global_dict = {}


def _init():
    """Reset the global store to its startup defaults.

    Initializes system funds, an empty rider list, the rider ID counter,
    the running flag and the simulated clock.
    """
    _global_dict.clear()
    _global_dict.update({
        "funds": int(config.SETTINGS["initial_funds"]),
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "system": None,
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
