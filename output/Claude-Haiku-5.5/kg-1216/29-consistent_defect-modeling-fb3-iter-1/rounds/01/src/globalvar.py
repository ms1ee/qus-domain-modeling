"""Global variable store shared across the simulator modules.

Keys used by the program:
    "riders"          -> list[Rider]
    "current_time"    -> int, simulated tick counter
    "rider_speed"     -> int, speed of newly created riders
    "rider_start_x"   -> int, spawn x coordinate of riders
    "rider_start_y"   -> int, spawn y coordinate of riders
    "system"          -> SystemManager instance
"""

from config import DEFAULT_CONFIG

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Returns:
        None
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "riders": [],
            "current_time": 0,
            "rider_speed": DEFAULT_CONFIG["rider_speed"],
            "rider_start_x": DEFAULT_CONFIG["rider_start_x"],
            "rider_start_y": DEFAULT_CONFIG["rider_start_y"],
        }
    )


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Hashable global key.
        value: Value to store.

    Returns:
        None
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Retrieve a value from the global store.

    Args:
        key: Global key to look up.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
