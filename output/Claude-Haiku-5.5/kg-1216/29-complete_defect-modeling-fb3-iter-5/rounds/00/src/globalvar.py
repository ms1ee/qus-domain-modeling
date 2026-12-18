"""Global variable storage shared across the dispatch simulator.

The store is a plain dictionary accessed through ``set_value`` and
``get_value``. ``_init`` resets every value to its default and is called
once at import time and again by ``system.init_system``.
"""

from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,       # funds available when the system starts
    "recruit_threshold": 300,   # funds needed to recruit a new rider
    "recruit_cost": 300,        # funds consumed by recruiting one rider
    "max_riders": 20,           # upper bound on simultaneous riders
    "rider_speed": 25,          # movement speed in units per tick
    "order_revenue": 100,       # income earned per completed delivery
    "rider_pay": 20,            # payout to the rider per completed delivery
    "load_penalty": 200,        # assignment penalty per order already held
    "max_rider_log": 10000,     # maximum log entries kept per rider
    "save_file": "dispatch_data.json",
    "log_level": "WARNING",
}

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its default values.

    Keys set by default:
        config: copy of the default configuration dictionary.
        riders: empty list of Rider objects.
        rider_id_counter: 0, last issued rider id.
        funds: initial funds taken from the configuration.
        is_running: True, controls the main loop.
        current_tick: 0, simulated time.
    """
    global _global_dict
    _global_dict = {
        "config": dict(DEFAULT_CONFIG),
        "riders": [],
        "rider_id_counter": 0,
        "funds": DEFAULT_CONFIG["initial_funds"],
        "is_running": True,
        "current_tick": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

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
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
