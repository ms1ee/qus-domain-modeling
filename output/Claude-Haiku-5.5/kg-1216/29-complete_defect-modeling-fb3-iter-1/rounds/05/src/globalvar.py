"""Global variable store for the food delivery dispatch simulator.

The store is a simple module-level dictionary. Values are accessed through
``set_value`` and ``get_value`` so that the rest of the program never touches
the underlying dictionary directly. Calling ``_init`` resets every entry to its
default value; it is invoked automatically when the module is first imported.

Keys used by the program:
    riders            -- list of Rider objects (dynamic, supports CRUD)
    orders            -- list of Order objects
    funds             -- system funds (int, may be negative)
    rider_id_counter  -- last rider ID handed out (int)
    order_id_counter  -- last order ID handed out (int)
    is_running        -- main loop control flag (bool)
    current_tick      -- simulated time in ticks (int)
    initial_funds     -- funds present at startup (int)
    hire_threshold    -- funds needed before a rider is recruited (int)
    hire_cost         -- funds deducted when a rider is recruited (int)
    order_fee         -- funds earned for each completed delivery (int)
"""

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default configuration.

    Riders and orders are reset to empty lists, the ID counters and tick are
    reset to zero, the running flag is set to True, and the economic
    parameters are loaded with their default values.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "initial_funds": 300,
        "funds": 300,
        "hire_threshold": 300,
        "hire_cost": 300,
        "order_fee": 100,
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
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
