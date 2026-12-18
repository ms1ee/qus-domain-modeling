"""Process-wide global variable storage for the dispatch simulator.

The storage is a simple dictionary that holds system-wide values such as
the system funds, the rider list, the rider ID counter, the running flag
and the simulated clock. Call ``_init()`` to reset every value to its
default.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        system_funds: 1000 (used for rider recruitment and operations).
        riders: empty list of Rider objects.
        rider_id_counter: 0 (last issued rider ID).
        system_running: True (controls the main loop).
        orders: empty list of Order objects (full order history).
        order_counter: 0 (last issued order ID).
        clock: 0 (simulated time in ticks).
    """
    global _global_dict
    _global_dict = {
        "system_funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "system_running": True,
        "orders": [],
        "order_counter": 0,
        "clock": 0,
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
        default: Value returned when ``key`` does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
