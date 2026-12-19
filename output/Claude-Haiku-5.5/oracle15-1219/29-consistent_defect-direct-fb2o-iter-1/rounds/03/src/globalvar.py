"""Global variable store shared by all simulator modules.

Values are kept in a module-level dictionary so that any module can read or
update shared state (system funds, riders, orders, simulated tick) without
passing references around explicitly.
"""

import logging
from typing import Any, Dict

logger = logging.getLogger("dispatch.globalvar")

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global dictionary to its default values.

    Default keys:
        funds: system funds (integer, may become negative).
        riders: list of Rider objects (key "riders").
        rider_id_counter: last issued rider ID.
        running: boolean controlling the main loop.
        tick: current simulated time.
        orders: list of Order objects.
        order_id_counter: last issued order ID.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_id_counter": 0,
    }
    logger.debug("Global variables initialised")


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


# Ensure the store is always usable, even before init_system() is called.
_init()
