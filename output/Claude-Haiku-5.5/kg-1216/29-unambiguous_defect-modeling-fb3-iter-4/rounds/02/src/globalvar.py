"""Process-wide shared state for the dispatch simulator.

System-wide values (funds, the rider list, the tick counter and so on) are
stored in a single dictionary so that modules can share them without
creating circular imports.
"""

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    The default values are an empty rider list, a zero rider ID counter,
    the running flag set to True, and the simulation clock at tick 0.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "funds": 0,
            "rider_id_counter": 0,
            "is_running": True,
            "current_tick": 0,
            "orders": [],
            "completed_orders": [],
        }
    )
    logger.debug("Global variable store initialised.")


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` when the key does not exist.
    """
    return _store.get(key)


# Make the store usable even if init_system() has not been called yet.
_init()
