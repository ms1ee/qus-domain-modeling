"""Process-wide variable store shared by the dispatch simulator modules.

The store is a simple dictionary accessed through :func:`set_value` and
:func:`get_value`. Keys used across the program include ``"funds"``,
``"riders"`` (a ``list[Rider]``), ``"rider_id_counter"``, ``"running"``,
``"time"``, ``"orders"``, ``"pending_orders"``, ``"order_id_counter"`` and
``"settings"``.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        funds: 1000 (system funds, may become negative).
        riders: empty list of Rider objects.
        rider_id_counter: 0 (auto-incrementing rider ID source).
        running: True (controls the main loop).
        time: 0 (simulated tick counter).
        orders: empty order history list.
        pending_orders: empty list of unassigned orders.
        order_id_counter: 0 (auto-incrementing order ID source).
        settings: empty dict, filled by the system initialisation.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
        "order_id_counter": 0,
        "settings": {},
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


def increment(key: str) -> int:
    """Increment an integer counter stored under ``key`` and return it.

    Args:
        key: Name of the counter variable.

    Returns:
        The new counter value after incrementing.
    """
    value = int(_global_dict.get(key, 0)) + 1
    _global_dict[key] = value
    return value


_init()
