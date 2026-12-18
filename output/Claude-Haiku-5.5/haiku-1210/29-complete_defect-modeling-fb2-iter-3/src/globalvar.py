"""Global variable store shared by the food delivery dispatch modules.

The store is a module-level dictionary accessed through ``set_value`` and
``get_value``. Keys used by the program include:

    "riders"        list[Rider]  active riders (managed by SystemManager)
    "current_tick"  int          simulated time, in ticks
    plus the configurable system parameters listed in ``DEFAULT_PARAMS``.
"""

from typing import Any, Dict

DEFAULT_PARAMS: Dict[str, int] = {
    "initial_funds": 0,
    "rider_speed": 10,
    "rider_hire_cost": 300,
    "recruit_threshold": 300,
    "order_fee": 200,
    "delivery_pay": 40,
    "max_orders_per_rider": 3,
}

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """(Re)initialise the global variable store with default values.

    The rider list is created empty, the tick counter is set to zero and all
    configurable parameters are reset to their defaults.
    """
    global _global_dict
    _global_dict = {"riders": [], "current_tick": 0}
    _global_dict.update(DEFAULT_PARAMS)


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
        default: Value returned when the key is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
