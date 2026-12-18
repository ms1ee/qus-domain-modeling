"""Process-wide global variable store.

Values such as the rider list, system funds and simulated time are kept
here so that every module can access the same shared state without
circular imports.
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Default keys:
        riders: empty list of Rider objects.
        funds: system funds (integer, may be negative).
        rider_id_counter: auto-increment counter for rider IDs.
        running_state: True while the main loop should keep running.
        simulated_time: current tick number.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running_state": True,
        "simulated_time": 0,
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when absent.
    """
    return _global_dict.get(key, default)


_init()
