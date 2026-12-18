"""Process-wide key/value store that acts as the single source of truth for shared state.

Keys used across the project:
    "funds"             int          System fund balance (may go negative).
    "rider_id_counter"  int          Last assigned rider ID.
    "is_running"        bool         Main loop control flag.
    "riders"            list[Rider]  Dynamic list of all riders.
    "current_time"      int          Simulated time in ticks.
    "pending_orders"    list[Order]  Orders waiting for a rider.
    "completed_orders"  list[Order]  Orders that have been delivered.
    "all_orders"        list[Order]  Every order created in this session.
    "config"            dict         System parameters (see DEFAULT_CONFIG).
"""

from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "rider_speed": 10,
    "start_position": [435, 385],
    "max_wait_ticks": 2,
}

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Existing lists are replaced by new empty lists so that no state leaks
    between simulation sessions.
    """
    _store.clear()
    _store.update(
        {
            "funds": DEFAULT_CONFIG["initial_funds"],
            "rider_id_counter": 0,
            "is_running": True,
            "riders": [],
            "current_time": 0,
            "pending_orders": [],
            "completed_orders": [],
            "all_orders": [],
            "config": dict(DEFAULT_CONFIG),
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
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
