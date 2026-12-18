"""Process-wide global variable store shared by the dispatch simulator.

The store holds the rider list, the order history, the simulated clock,
a reference to the running SystemManager, and the configuration dictionary.
"""

import copy
from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 300,        # funds available at startup
    "recruit_threshold": 300,    # funds needed to trigger rider recruitment
    "recruit_cost": 300,         # funds consumed by each recruitment
    "delivery_fee": 100,         # funds earned per completed delivery
    "rider_speed": 1,            # movement speed in units per tick
    "max_ticks_per_order": 10000 # safety cap when simulating one order
}

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default contents.

    Creates empty rider and order lists, sets the simulated tick to 0,
    clears the system reference and loads a fresh copy of the default
    configuration.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "current_tick": 0,
        "system": None,
        "config": copy.deepcopy(DEFAULT_CONFIG),
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable (for example ``"riders"``).
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
