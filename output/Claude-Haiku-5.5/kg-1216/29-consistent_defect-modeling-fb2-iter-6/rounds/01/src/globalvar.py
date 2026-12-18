"""Process-wide global variable storage.

Simulation state (funds, riders, orders, simulated time, configuration) is
kept in a module-level dictionary so that any module can share it without
creating circular imports.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)

_global_dict: dict = {}


def _init() -> None:
    """Reset the global dictionary and create the default containers.

    The "riders" key holds the dynamic list of Rider objects and the
    "orders" key holds the list of Order objects.
    """
    global _global_dict
    _global_dict = {"riders": [], "orders": []}
    logger.debug("Global variable store initialised")


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` when missing.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
