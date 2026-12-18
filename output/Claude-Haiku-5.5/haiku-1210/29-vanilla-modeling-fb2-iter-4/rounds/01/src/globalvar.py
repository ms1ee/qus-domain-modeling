"""Process-wide key/value store used to share system-level state.

The store is intentionally simple: it is reset by ``_init()`` at system
start-up and accessed through ``set_value`` / ``get_value``. Well-known keys
include ``"system"`` (the SystemManager), ``"riders"`` (list of Rider objects),
``"orders"`` (list of Order objects) and ``"simulated_time"`` (current tick).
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
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under ``key``.

    Args:
        key: Identifier used with ``set_value``.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _global_dict.get(key)
