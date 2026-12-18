"""Process-wide key/value store used as the system's global variable table.

The store is a plain dictionary kept at module level. Call ``_init()`` once
at startup to reset every value to the PRD defaults. Other modules read and
write shared state (funds, rider list, simulated tick, order list) through
``get_value`` and ``set_value``.
"""

from config import CONFIG

_global_dict = {}


def _init():
    """Reset the global store and create the default entries.

    Defaults follow the PRD: system funds from configuration, an empty rider
    list, rider ID counter 0, running state True, tick 0 and an empty order
    list.
    """
    _global_dict.clear()
    _global_dict["funds"] = CONFIG["initial_funds"]
    _global_dict["riders"] = []
    _global_dict["rider_id_counter"] = 0
    _global_dict["running"] = True
    _global_dict["tick"] = 0
    _global_dict["orders"] = []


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
