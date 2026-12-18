"""Global variable store shared by the food delivery dispatch simulator.

The store is a simple module-level dictionary. Call ``_init()`` to reset it
to default values, then use ``set_value`` / ``get_value`` to read and write
entries. The key ``"riders"`` holds the list of ``Rider`` objects.
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its default values.

    Default entries:
        riders: empty list of Rider objects.
        funds: system funds (integer, may be negative).
        rider_id_counter: last rider id issued (0 means none yet).
        order_id_counter: last order id issued (0 means none yet).
        is_running: main loop control flag.
        current_tick: simulated time, incremented once per tick.
        delivery_fee: funds credited per completed delivery.
        recruit_threshold / recruit_cost: funds needed to hire a rider and
            the amount deducted when a rider is hired.
        max_riders: upper bound on the number of riders.
        rider_speed: default rider speed in units per tick.
        load_penalty: distance penalty per already-assigned order.
        max_ticks_per_order: safety limit when waiting for a delivery.
    """
    global _global_vars
    _global_vars = {
        "riders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "delivery_fee": 100,
        "recruit_threshold": 300,
        "recruit_cost": 300,
        "max_riders": 50,
        "rider_speed": 50,
        "load_penalty": 150,
        "max_ticks_per_order": 10000,
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_vars.get(key, default)


_init()
