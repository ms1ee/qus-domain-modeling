"""Process-wide global variable store.

The store is a simple dictionary wrapper so that modules such as ``rider``
and ``order`` can read shared simulation state (riders, simulated tick, funds)
without importing the system manager, which avoids circular imports.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to its default values.

    Default keys:
        riders: empty list of Rider objects.
        rider_id_counter: 0, used to generate unique rider IDs.
        funds: 0 (the system initializer sets the real starting funds).
        tick: 0, the current simulated time.
        is_running: True, controls the main loop.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "tick": 0,
        "is_running": True,
    }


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
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
