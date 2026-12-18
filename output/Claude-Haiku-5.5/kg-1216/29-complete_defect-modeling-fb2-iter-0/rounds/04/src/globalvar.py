"""Process-wide key/value store shared by the dispatch simulator modules.

Keys used by the program:
    "riders"        -> list[Rider]  the live rider roster
    "funds"         -> int          system funds (may be negative)
    "current_tick"  -> int          simulated time (one unit per tick)
    "config"        -> dict         system parameters
"""

from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, int] = {
    "map_size": 800,
    "cell_size": 100,
    "grid_size": 8,
    "initial_funds": 300,
    "rider_hire_cost": 300,
    "recruit_threshold": 300,
    "delivery_fee": 120,
    "rider_speed": 100,
    "max_riders": 20,
    "load_penalty": 150,
}

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its startup defaults.

    Creates an empty rider list, sets funds to the configured initial value,
    sets the simulated time to zero and stores a copy of the default config.
    """
    global _store
    _store = {
        "riders": [],
        "funds": DEFAULT_CONFIG["initial_funds"],
        "current_tick": 0,
        "config": dict(DEFAULT_CONFIG),
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store."""
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if absent."""
    return _store.get(key, default)


_init()
