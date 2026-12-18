"""Process-wide key/value store for shared dispatch state.

Keys used by the system:

* ``riders`` - list of ``rider.Rider`` objects (dynamic, supports CRUD)
* ``funds`` - integer system funds (may be negative)
* ``rider_id_counter`` - last issued rider ID (auto-incrementing)
* ``running`` - boolean flag controlling the main loop
* ``current_time`` - simulated clock, one unit per tick
* ``orders`` - list of ``order_model.Order`` objects (order history)
* ``order_counter`` - last issued order ID
* ``rider_speed``, ``recruit_threshold``, ``recruit_cost``, ``delivery_fee``
  - configurable system parameters
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """(Re)initialise the global store with default system parameters.

    The rider list starts empty, the rider ID counter starts at 0, the
    running flag is True and the simulated clock starts at 0. Funds
    start at 300 so that the first rider can be recruited immediately.
    Riders move 10 units per tick by default (one 100-unit cell per 10 ticks).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": 300,
        "rider_id_counter": 0,
        "running": True,
        "current_time": 0,
        "orders": [],
        "order_counter": 0,
        "rider_speed": 10,
        "recruit_threshold": 300,
        "recruit_cost": 300,
        "delivery_fee": 100,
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
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
