"""Global variable store shared across the dispatch simulator.

The store is a simple module-level dictionary. Keys used by the program
include ``"riders"`` (the live list of ``Rider`` objects) and
``"current_tick"`` (the current simulated time).
"""

_global_dict = {}


def _init():
    """Initialise the global variable dictionary with default keys.

    Calling this function resets every stored value, so it should be called
    once at program start-up (see ``system.init_system``).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "current_tick": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _global_dict.get(key)


_init()
