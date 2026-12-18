"""Process-wide key/value store for the food delivery dispatch simulator.

The store holds the rider list (key ``"riders"``), the system funds, the rider
ID counter, the running flag, the simulated tick counter, and the order
history. Other modules access shared state exclusively through
:func:`get_value` and :func:`set_value`.
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        riders: empty list of Rider objects.
        funds: 1000 (system funds, may become negative).
        rider_id_counter: 0 (last issued rider ID).
        running: True (controls the main loop).
        tick: 0 (simulated time).
        orders: empty order history.
        pending_orders: empty queue of orders waiting for a rider.
    """
    _global_vars.clear()
    _global_vars.update(
        {
            "riders": [],
            "funds": 1000,
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
            "pending_orders": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_vars.get(key, default)


_init()
