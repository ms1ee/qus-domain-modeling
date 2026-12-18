"""Process-wide key/value store shared by the simulator modules.

The store holds shared runtime state such as the rider list (key "riders"),
the simulated clock (key "current_tick") and the loaded configuration
(key "config").
"""

_global_dict = {}


def _init():
    """Reset the global store to an empty state."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the global value.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier used with :func:`set_value`.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)
