"""Process-wide storage for shared simulation state.

Keys used across the program:
    "config"            -> dict of system parameters
    "funds"             -> int (may be negative)
    "rider_id_counter"  -> int, auto-incrementing rider identifier source
    "is_running"        -> bool, controls the main loop
    "simulated_time"    -> int, number of elapsed ticks
    "recruitment_cost"  -> int, cost of recruiting one rider
    "riders"            -> list[Rider]
    "orders"            -> list[Order]
    "order_id_counter"  -> int, auto-incrementing order identifier source
"""

from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 5000,
    "recruitment_cost": 800,
    "max_riders": 10,
    "rider_speed_min": 20,
    "rider_speed_max": 30,
    "delivery_fee": 60,
    "load_penalty": 150,
}

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its startup defaults.

    Returns:
        None
    """
    _global_vars.clear()
    _global_vars.update(
        {
            "config": dict(DEFAULT_CONFIG),
            "funds": int(DEFAULT_CONFIG["initial_funds"]),
            "rider_id_counter": 0,
            "is_running": True,
            "simulated_time": 0,
            "recruitment_cost": int(DEFAULT_CONFIG["recruitment_cost"]),
            "riders": [],
            "orders": [],
            "order_id_counter": 0,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.

    Returns:
        None
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_vars.get(key, default)


_init()
