"""Global variable storage shared by the dispatch system modules."""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values.

    Defaults:
        funds: 1000 (system funds, may go negative).
        riders: empty list of Rider objects.
        rider_id_counter: 0 (last issued rider id).
        running: True (main loop control flag).
        current_time: 0 (simulated tick counter).
        orders: all Order objects created so far.
        pending_orders: orders not yet assigned to a rider.
        order_history: dictionaries of completed orders.
    """
    _global_vars.clear()
    _global_vars.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "current_time": 0,
            "orders": [],
            "pending_orders": [],
            "order_history": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under ``key``."""
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if missing."""
    return _global_vars.get(key, default)


_init()
