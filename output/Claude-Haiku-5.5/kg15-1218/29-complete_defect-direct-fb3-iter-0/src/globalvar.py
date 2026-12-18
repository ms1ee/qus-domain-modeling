"""Global variable store shared by the dispatch simulator modules.

Keys used across the program:
    riders             list[Rider] - all registered riders
    rider_id_counter   int         - last issued rider ID
    funds              int         - system funds (may be negative)
    running            bool        - main loop control flag
    sim_time           int         - simulated time in ticks
    orders             list[Order] - every order created in this session
    completed_orders   list[Order] - orders that were delivered
    config             dict        - system parameters
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Sets up an empty rider list, a zeroed rider ID counter, the running
    flag, simulated time, and empty order lists.  Funds and configuration
    are populated later by the system initialisation code.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "sim_time": 0,
        "orders": [],
        "completed_orders": [],
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
