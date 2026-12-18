"""Global variable store shared by the simulator modules.

The store is a simple module-level dictionary. ``_init()`` resets it to the
default system state, ``set_value()`` writes a key and ``get_value()`` reads
one. The rider list lives under the key ``"riders"``.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Initialize (or reset) the global store with the default system state.

    Defaults:
        funds: 1000 system funds.
        riders: empty rider list.
        rider_id_counter: 0, last issued rider ID.
        running: True, controls the main loop.
        time: 0, current simulation tick.
        orders: empty order list (order history and active orders).
        recruit_threshold: 300, minimum funds needed to recruit a rider.
        recruit_cost: 500, funds deducted per recruited rider.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "recruit_threshold": 300,
        "recruit_cost": 500,
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
