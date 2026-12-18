"""Global variable storage shared across the simulator modules.

The storage is a simple module-level dictionary. Call ``_init()`` to reset
all values to their defaults, then use ``set_value`` / ``get_value`` to read
and write entries such as ``"riders"`` (a ``list`` of ``Rider`` objects).
"""

_global_dict = {}


def _init():
    """Reset the global storage to its default values.

    Default keys:
        funds: System funds (int, may become negative).
        rider_id_counter: Auto-incrementing counter used for unique rider IDs.
        is_running: Boolean flag controlling the main loop.
        current_tick: Current simulated time (int).
        riders: Dynamic list of ``Rider`` objects.
        orders: List of every accepted ``Order`` object.
    """
    global _global_dict
    _global_dict = {
        "funds": 0,
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "riders": [],
        "orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global storage.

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


# Make sure the storage is always usable, even before init_system() runs.
_init()
