"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary. ``_init()`` must be called once at system
start-up; it resets every key to its default value.
"""

import logging

import config

logger = logging.getLogger(__name__)

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Defaults:
        system_funds: 1000
        riders: empty list
        rider_id_counter: 0
        running: True
        current_tick: 0
        all_orders / pending_orders: empty lists
    """
    global _global_dict
    _global_dict = {
        "system_funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "current_tick": 0,
        "all_orders": [],
        "pending_orders": [],
    }
    logger.debug("Global variables initialised")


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
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
