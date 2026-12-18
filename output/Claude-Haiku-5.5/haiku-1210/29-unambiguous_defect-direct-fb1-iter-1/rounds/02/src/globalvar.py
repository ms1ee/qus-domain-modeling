"""Process-wide key/value store used as the system's global variable table.

The store is a plain dictionary kept at module level. Call ``_init()`` once
at startup to reset every value. Other modules read and write shared state
(funds, rider list, simulated tick, order list) through ``get_value`` and
``set_value``.
"""

_global_dict = {}


def _init():
    """Reset the global store and create the default entries.

    The ``"riders"`` entry is created as an empty list so that rider
    management code can append to it without extra checks.
    """
    _global_dict.clear()
    _global_dict["riders"] = []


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
        key: Identifier of the global value.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
