"""Process-wide global variable store for the food delivery dispatch system.

The store is a plain dictionary. Call :func:`_init` once at startup to reset
it to default values. Keys used across the program:

* ``system_funds`` (int): current system fund balance, may be negative.
* ``riders`` (list[Rider]): all riders currently in service.
* ``rider_id_counter`` (int): last issued rider identifier.
* ``system_running`` (bool): control flag for the main loop.
* ``orders`` (list[Order]): every order created in this session.
* ``tick`` (int): current simulated time.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store to its default values.

    Returns:
        None
    """
    global _global_dict
    _global_dict = {
        "system_funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "system_running": True,
        "orders": [],
        "tick": 0,
    }
    logger.debug("Global variables initialised")


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.

    Returns:
        None
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
