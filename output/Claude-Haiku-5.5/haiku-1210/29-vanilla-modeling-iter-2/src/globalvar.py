"""Global state store for the food delivery dispatch simulator.

All mutable system-wide values live in one dictionary so that modules can
share state without creating circular imports. The store is reset with
``_init()`` and accessed through ``set_value`` / ``get_value``.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        funds: 1000 (initial system funds)
        riders: empty list of Rider objects
        rider_id_counter: 0 (last issued rider ID)
        running: True (main loop control flag)
        current_tick: 0 (simulated time)
        pending_orders: empty list of orders waiting for a rider
        orders: empty order history list
        order_counter: 0 (last issued order ID)
        config: system parameters (see DEFAULT_CONFIG keys)
    """
    _store.clear()
    _store.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "current_tick": 0,
            "pending_orders": [],
            "orders": [],
            "order_counter": 0,
            "config": {
                "start_funds": 1000,
                "recruit_cost": 300,
                "recruit_threshold": 300,
                "rider_speed": 10,
                "spawn_x": 435,
                "spawn_y": 385,
                "max_orders_per_rider": 1,
            },
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable (e.g. ``"riders"``).
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


# Initialise defaults so that modules can be imported and used safely.
_init()
