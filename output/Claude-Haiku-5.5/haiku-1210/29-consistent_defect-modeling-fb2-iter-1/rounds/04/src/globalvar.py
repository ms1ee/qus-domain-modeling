"""Global variable storage shared across the simulator modules.

The module keeps a single dictionary that acts as a process-wide registry.
Keys used by the program include ``"riders"`` (the list of Rider objects) and
``"currentTick"`` (the simulated time counter).
"""

_global_dict = {}


def _init():
    """Reset the global variable registry to an empty state.

    Called once during system startup so that every run begins from a clean
    slate.
    """
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Hashable identifier for the value (for example ``"riders"``).
        value: Any Python object to be stored.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Retrieve a value previously stored under the given key.

    Args:
        key: Identifier used with :func:`set_value`.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
