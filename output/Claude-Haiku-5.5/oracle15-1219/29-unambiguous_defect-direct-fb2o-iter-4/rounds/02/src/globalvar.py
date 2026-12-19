"""Global variable store shared by all simulator modules.

Keys used across the program:
    funds (int)            - system funds, may be negative
    riders (list[Rider])   - dynamic list of rider objects
    rider_id_counter (int) - auto-incrementing rider id source
    order_counter (int)    - auto-incrementing order id source
    orders (list[Order])   - full order history
    running (bool)         - main loop control flag
    current_tick (int)     - simulated time in ticks
    rider_cost (int)       - cost deducted per recruited rider
    max_riders (int)       - upper bound on the rider count
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its startup default value.

    The rider list is recreated as an empty list, the rider id counter is
    set to 0 and the running flag is set to True.
    """
    _store.clear()
    _store.update(
        {
            "funds": 5000,
            "riders": [],
            "rider_id_counter": 0,
            "order_counter": 0,
            "orders": [],
            "running": True,
            "current_tick": 0,
            "rider_cost": 1000,
            "max_riders": 10,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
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
