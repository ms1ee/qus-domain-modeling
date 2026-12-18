"""Global variable store shared by the food delivery dispatch simulator.

Values live in a module-level dictionary so that any module can read or write
system-wide state (system funds, the rider list, simulated time, ...) without
passing references around explicitly.

Recognised keys:
    funds            -- system funds (int, may become negative)
    riders           -- list of Rider objects ("riders" key per the interface)
    rider_id_counter -- last issued rider ID (int)
    running          -- main loop control flag (bool)
    orders           -- list of active (not yet completed) Order objects
    order_history    -- list of completed Order objects
    time             -- simulated time in ticks (int)
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults follow the PRD:
        funds = 1000, riders = [], rider_id_counter = 0, running = True,
        orders = [], order_history = [], time = 0.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "orders": [],
        "order_history": [],
        "time": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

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
