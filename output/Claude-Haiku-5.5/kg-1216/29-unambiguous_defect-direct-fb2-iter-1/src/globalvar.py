"""Global variable store shared by all simulator modules.

The store is a simple dictionary accessed through :func:`set_value` and
:func:`get_value`. Recognised keys include:

* ``"funds"``: integer system funds (may be negative).
* ``"riders"``: list of :class:`rider.Rider` objects.
* ``"rider_id_counter"``: last allocated rider ID.
* ``"running"``: boolean controlling the main loop.
* ``"time"``: current simulated tick.
* ``"orders"``: list of all :class:`order_model.Order` objects.
* ``"order_id_counter"``: last allocated order ID.
"""

_global_dict = {}


def _init():
    """Reset the global store to its empty startup layout.

    Every list-valued key is created as a fresh empty list so that no state
    leaks between resets.
    """
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "order_id_counter": 0,
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
