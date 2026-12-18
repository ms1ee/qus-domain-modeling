"""Process-wide key/value store shared by the dispatch modules.

The store is a plain dictionary held at module level. ``_init()`` resets it
and is called automatically when the module is first imported so that
``get_value`` and ``set_value`` are always usable.

Well-known keys used by the program:
    funds, riders, rider_id_counter, running, tick, map_size,
    order_history, pending_orders
"""

_global_dict = {}


def _init():
    """Reset the global variable table to an empty dictionary."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _global_dict.get(key)


_init()
