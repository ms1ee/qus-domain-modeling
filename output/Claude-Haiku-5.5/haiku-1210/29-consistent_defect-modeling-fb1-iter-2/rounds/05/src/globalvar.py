"""Global variable storage for the food delivery dispatch simulator.

All shared runtime state (system funds, rider list, rider ID counter, running
flag, simulated tick, order list and configuration parameters) is kept in a
single module-level dictionary so that every module observes the same values.
"""

from __future__ import annotations

from typing import Any

_global_vars: dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its startup default.

    Defaults:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        is_running: True
        current_tick: 0
        orders: empty list
        order_id_counter: 0
        config: recruitment and startup parameters
    """
    _global_vars.clear()
    _global_vars.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "is_running": True,
            "current_tick": 0,
            "orders": [],
            "order_id_counter": 0,
            "config": {
                "initial_funds": 1000,
                "recruit_fund_threshold": 300,
                "recruit_cost": 500,
            },
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global variable table.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` when the key does not exist.
    """
    return _global_vars.get(key)


_init()
