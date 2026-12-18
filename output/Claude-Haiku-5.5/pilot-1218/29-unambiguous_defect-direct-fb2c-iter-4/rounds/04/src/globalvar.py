"""Process-wide shared state storage.

All mutable system-level data (funds, rider list, rider ID counter, running
flag, simulated clock and order list) is kept in a single dictionary so that
every module observes the same values.
"""

from typing import Any, Dict

import config

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its default value.

    Default values:
        funds: initial system funds.
        riders: empty rider list.
        rider_counter: 0, used to generate unique rider IDs.
        running: True, controls the main loop.
        tick: 0, the simulated time unit counter.
        orders: empty list of all orders created so far.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "funds": config.INITIAL_FUNDS,
            "riders": [],
            "rider_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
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
