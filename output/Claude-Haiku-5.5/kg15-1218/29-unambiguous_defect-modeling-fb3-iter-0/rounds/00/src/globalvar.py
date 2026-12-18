"""Process-wide global variable store.

Keys used by the program:
    funds, riders, rider_id_counter, is_running, current_tick, orders,
    plus configurable parameters (recruitment_cost, max_riders, ...).
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default values of a fresh system."""
    _store.clear()
    _store.update(
        {
            "funds": 1000,
            "initial_funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "is_running": True,
            "current_tick": 0,
            "orders": [],
            "recruitment_cost": 100,
            "max_riders": 50,
            "min_speed": 20,
            "max_speed": 40,
            "recruit_distance_threshold": 300,
            "state_file": "state.json",
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


def get_tick() -> int:
    """Return the current simulated tick as an integer."""
    value = _store.get("current_tick", 0)
    return int(value) if value is not None else 0


_init()
