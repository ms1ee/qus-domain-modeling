"""Process-wide variable store shared by the dispatch simulator.

Values live in a module-level dictionary so that any module can read or update
shared state (system funds, rider list, order list, simulated clock) without
creating circular imports.  The ``"riders"`` key always holds a list of
``Rider`` objects.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to a fresh state.

    After initialisation the ``"riders"`` key exists and holds an empty list.
    """
    global _global_dict
    _global_dict = {"riders": []}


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
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
