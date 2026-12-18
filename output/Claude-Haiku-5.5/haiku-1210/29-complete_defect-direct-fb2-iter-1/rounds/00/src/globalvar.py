"""Process-wide key/value store for shared simulation state.

Keys used by the program:
    riders (list[Rider]), orders (list[Order]), funds (int),
    rider_id_counter (int), order_id_counter (int), running (bool),
    tick (int), config (dict).
"""

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values."""
    _store.clear()
    _store.update({
        "riders": [],
        "orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "running": True,
        "tick": 0,
        "config": {},
    })
    logger.debug("Global variable store initialised")


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
