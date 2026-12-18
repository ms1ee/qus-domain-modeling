"""Process-wide key/value store holding the mutable simulator state.

Keys used by the simulator:
    funds, riders, rider_id_counter, running, simulated_time,
    pending_orders, orders, completed_orders,
    recruit_cost, recruit_min_funds, rider_speed.

Call :func:`_init` at startup to reset every key to its default value.
"""

from typing import Any, Dict

import config

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Sets system funds, an empty rider list, the rider ID counter, the
    running flag, the simulated clock and empty order lists.
    """
    global _global_dict
    _global_dict = {
        "funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "simulated_time": 0,
        "pending_orders": [],
        "orders": [],
        "completed_orders": [],
        "recruit_cost": config.RECRUIT_COST,
        "recruit_min_funds": config.RECRUIT_MIN_FUNDS,
        "rider_speed": config.RIDER_SPEED,
    }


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
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
