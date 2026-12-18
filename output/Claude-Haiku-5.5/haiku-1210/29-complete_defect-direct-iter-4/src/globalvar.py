"""Global variable store used to share system-wide state between modules.

The store is a simple dictionary. Call ``_init()`` to reset it to the
default values. Well-known keys are:

* ``"riders"``: list of ``Rider`` objects (dynamic array, supports CRUD).
* ``"orders"``: list of ``Order`` objects (order history and active orders).
* ``"funds"``: integer system fund balance (may be negative).
* ``"rider_id_counter"``: last rider ID handed out.
* ``"order_id_counter"``: last order ID handed out.
* ``"running"``: boolean controlling the main loop.
* ``"tick"``: current simulated time (number of ticks elapsed).
"""

import logging

logger = logging.getLogger(__name__)

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Sets up an empty rider list, zeroed ID counters, zero funds, the
    simulation clock at tick 0 and the running flag set to True.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "running": True,
        "tick": 0,
    }
    logger.debug("Global variable store initialised")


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
        default: Value returned when ``key`` does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


def next_id(key):
    """Increment the integer counter stored under ``key`` and return it.

    Args:
        key: Name of the counter variable.

    Returns:
        The new counter value (starting from 1).
    """
    value = int(_global_dict.get(key, 0)) + 1
    _global_dict[key] = value
    return value


_init()
