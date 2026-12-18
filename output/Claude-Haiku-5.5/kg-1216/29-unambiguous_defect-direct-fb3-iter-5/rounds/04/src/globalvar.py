"""Process-wide global variable store shared by the simulator modules.

Values are kept in a module-level dictionary. ``_init()`` resets the store to
its default layout (an empty rider list). ``set_value`` and ``get_value`` are
used to read and write the shared values, for example the ``"riders"`` list.
"""

_global_dict = {}


def _init():
    """Reset the global store to its default contents."""
    _global_dict.clear()
    _global_dict["riders"] = []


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
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
