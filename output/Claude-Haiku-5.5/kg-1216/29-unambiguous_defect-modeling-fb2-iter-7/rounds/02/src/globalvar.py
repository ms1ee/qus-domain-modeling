"""Global variable store shared across the dispatch simulator modules.

The store is a simple module-level dictionary. Call ``_init()`` once at
startup to reset it, then use ``set_value`` / ``get_value`` to read and write
entries such as the rider list (key ``"riders"``) and the simulated clock
(key ``"current_tick"``).
"""

_global_dict = {}


def _init():
    """Reset the global variable store to its initial, empty state.

    The rider list under the key ``"riders"`` is always created so that
    other modules can rely on it being present.
    """
    global _global_dict
    _global_dict = {}
    _global_dict["riders"] = []


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is not present.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
