"""Global variable store shared across the dispatch simulator.

The store is a simple module-level dictionary. ``_init()`` resets it to the
default system values, and ``set_value``/``get_value`` read and write entries.
Recognised keys include ``"funds"``, ``"riders"`` (a list of Rider objects),
``"rider_id_counter"``, ``"is_running"``, ``"current_time"``,
``"order_id_counter"`` and ``"config"``.
"""

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_global_dict: Dict[str, Any] = {}


def _init():
    """Reset the global store to the default system parameters.

    Default values:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        is_running: True
        current_time: 0
        order_id_counter: 0
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_time": 0,
        "order_id_counter": 0,
    }
    logger.debug("Global variables initialised")


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing (defaults to None).

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
