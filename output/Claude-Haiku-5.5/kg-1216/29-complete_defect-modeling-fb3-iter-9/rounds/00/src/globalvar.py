"""Process-wide variable store shared by the dispatch simulator modules.

Keys used by the program:
    "riders"            list[Rider]  - every rider recruited in this session
    "rider_id_counter"  int          - last issued rider id
    "funds"             int          - system fund balance (may be negative)
    "is_running"        bool         - main loop control flag
    "current_tick"      int          - simulated time (one tick per loop step)
    "orders"            list[Order]  - every order created in this session
    "next_order_id"     int          - next order id to issue
    "config"            dict         - system parameters (loaded from config.json)
"""

import copy
from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 100,
    "spawn_x": 50,
    "spawn_y": 50,
    "load_penalty": 200,
    "max_ticks_per_order": 10000,
    "history_file": "dispatch_state.json",
}

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its startup value.

    Riders list starts empty, rider id counter is 0, the system is running,
    the simulated clock is at tick 0 and the configuration uses defaults.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "funds": int(DEFAULT_CONFIG["initial_funds"]),
            "is_running": True,
            "current_tick": 0,
            "orders": [],
            "next_order_id": 1,
            "config": copy.deepcopy(DEFAULT_CONFIG),
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store."""
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` when absent."""
    return _store.get(key, default)


_init()
