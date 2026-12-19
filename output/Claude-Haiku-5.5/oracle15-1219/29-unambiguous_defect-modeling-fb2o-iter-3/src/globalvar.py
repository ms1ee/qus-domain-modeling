"""Process-wide key/value store for the dispatch simulator.

The store holds the system funds, the rider list (key ``"riders"``), the rider
ID counter, the running flag, the simulated clock and the order registry.
"""

from typing import Any, Dict

import config

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default values defined in ``config``.

    Initial values:
        funds: ``config.INITIAL_FUNDS``
        riders: empty list
        rider_id_counter: 0
        is_running: True
        current_tick: 0
        orders: empty list
        order_id_counter: 0
    """
    global _global_dict
    _global_dict = {
        "funds": config.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "orders": [],
        "order_id_counter": 0,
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
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
