"""Process-wide shared state store.

Holds system-level values such as the rider list (key ``"riders"``), the
order history (key ``"orders"``) and the simulation clock (key
``"current_tick"``).
"""

_global_vars = {}


def _init():
    """Reset the global variable store to an empty state."""
    _global_vars.clear()


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object.
    """
    _global_vars[key] = value


def get_value(key, default=None):
    """Retrieve the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _global_vars.get(key, default)
