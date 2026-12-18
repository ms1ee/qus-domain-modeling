"""Process-wide global variable store.

This module keeps shared runtime state (rider list, order history, funds,
simulated clock, and so on) in a simple dictionary so that modules can
exchange data without circular imports.

Typical keys:
    "riders"       -> list[Rider]
    "orders"       -> list[Order]
    "funds"        -> int
    "current_tick" -> int
    "is_running"   -> bool
"""

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default state.

    Creates empty rider and order lists, sets the simulated clock to zero and
    marks the system as running.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 0,
        "current_tick": 0,
        "is_running": True,
        "rider_id_counter": 0,
    }
    logger.debug("Global variable store initialised.")


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


# Initialise the store on import so that get_value/set_value are always usable.
_init()
