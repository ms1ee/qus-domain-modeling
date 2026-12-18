"""Global variable storage shared across the dispatch simulator.

The store is a simple module-level dictionary. Key ``"riders"`` holds the
live ``list[Rider]`` used by the rest of the program.
"""

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_global_dict: Dict[str, Any] = {}


def _init():
    """Initialise the global variable store with default system values.

    Default keys:
        funds: system funds (int, starts at 1000).
        riders: list of Rider objects (starts empty).
        rider_id_counter: last issued rider id (starts at 0).
        running: main loop control flag (starts True).
        tick: simulated time, incremented once per loop iteration.
        orders: list of every Order created in this session.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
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
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when missing.
    """
    return _global_dict.get(key, default)


# Make the store usable even before init_system() is called explicitly.
_init()
