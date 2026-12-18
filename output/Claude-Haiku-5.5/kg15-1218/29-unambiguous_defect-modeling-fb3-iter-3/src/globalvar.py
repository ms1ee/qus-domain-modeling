"""Process-wide shared variables for the food delivery dispatch simulator.

The registry is a simple module-level dictionary. The key ``"riders"``
holds the list of active ``Rider`` objects, and the key ``"tick"`` holds the
current simulated time. Other modules read these values instead of importing
the system manager, which keeps the module dependency graph acyclic.
"""

_global_vars = {}


def _init():
    """Reset all shared variables to their startup defaults.

    Creates an empty rider list and sets the simulated clock to tick 0.
    """
    _global_vars.clear()
    _global_vars["riders"] = []
    _global_vars["tick"] = 0


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the shared variable.
        value: Any Python object to store.
    """
    _global_vars[key] = value


def get_value(key):
    """Return the value stored under the given key.

    Args:
        key: Name of the shared variable.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _global_vars.get(key)


_init()
