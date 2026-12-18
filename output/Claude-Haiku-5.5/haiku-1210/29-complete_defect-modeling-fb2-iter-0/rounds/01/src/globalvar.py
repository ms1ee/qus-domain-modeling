"""Process-wide storage for shared simulation objects.

The module keeps a single dictionary that other modules use to publish and
look up shared state such as the rider list (``"riders"``), the simulated
clock (``"current_time"``) and the order history (``"orders"``).
"""

_global_dict = {}


def _init():
    """Initialise (or reset) the global variable dictionary.

    Existing values are discarded, so this should be called once at system
    startup before any other module reads or writes shared state.
    """
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Identifier of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier of the global variable.
        default: Value returned when ``key`` has not been set.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
