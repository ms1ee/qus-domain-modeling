"""Process-wide key/value store used for shared system state.

The store holds the rider list (key ``"riders"``), the order history, the
system funds, the rider ID counter, the running flag, the simulated clock and
the loaded configuration.
"""

_global_values = {}


def _init():
    """Reset the global store to its startup defaults."""
    _global_values.clear()
    _global_values["riders"] = []
    _global_values["orders"] = []
    _global_values["funds"] = 0
    _global_values["rider_id_counter"] = 0
    _global_values["running"] = True
    _global_values["current_tick"] = 0
    _global_values["config"] = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_values[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_values.get(key, default)
