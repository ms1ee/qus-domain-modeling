"""Process-wide key/value store for global system variables.

Keys used by the program:
    funds, riders, rider_counter, order_counter, orders, order_history,
    running, tick.
"""

import logging

import config

logger = logging.getLogger(__name__)

_store = {}


def _init():
    """Reset the global store to its initial values.

    Sets system funds, an empty rider list, the rider ID counter (0),
    the running flag (True) and the simulated clock (tick 0).
    """
    _store.clear()
    _store.update(
        {
            "funds": config.get_setting("initial_funds"),
            "riders": [],
            "rider_counter": 0,
            "order_counter": 0,
            "orders": [],
            "order_history": [],
            "running": True,
            "tick": 0,
        }
    )
    logger.debug("Global variables initialised")


def set_value(key, value):
    """Store a value under ``key``.

    Args:
        key: Variable name.
        value: Any Python object.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)
