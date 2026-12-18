"""Process-wide key/value store shared by all simulator modules.

Keys used by the program:
    funds (int), riders (list[Rider]), rider_id_counter (int),
    order_id_counter (int), running (bool), time (int tick),
    orders (list[Order]), pending_orders (list[Order]),
    config (dict), grid (dict).
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Sets system funds to 1000, an empty rider list, the rider ID counter to 0,
    the order ID counter to 0, the running flag to True and the simulated time
    to tick 0.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or None if the key does not exist.
    """
    return _global_dict.get(key)


def get_tick() -> int:
    """Return the current simulated tick as an integer (0 if unset)."""
    value = _global_dict.get("time", 0)
    return value if isinstance(value, int) else 0


_init()
