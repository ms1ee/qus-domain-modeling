"""Process-wide key/value store used to share global state between modules.

Typical keys:
    "riders"       -> list[Rider]   the live rider list
    "current_tick" -> int           the current simulated time
    "system"       -> SystemManager the running system instance
"""

_global_dict = {}


def _init():
    """Initialise (or reset) the global variable dictionary."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key`` in the global dictionary.

    Args:
        key: Hashable key identifying the global variable.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Key to look up.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
