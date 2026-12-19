"""Global variable storage for the food delivery dispatch simulator.

The module keeps a single process-wide dictionary of shared state such as
system funds, the rider list, the rider ID counter and the simulated clock.
Call ``_init()`` to reset every value to its default.
"""

from typing import Any

_GLOBALS: dict = {}


def _init() -> None:
    """Reset all global variables to their default values.

    Defaults:
        funds: 1000 (used for rider recruitment and operating costs).
        riders: empty list of Rider objects.
        rider_id_counter: 0 (auto-incremented for unique rider IDs).
        running_state: True (controls the main loop).
        tick: 0 (simulated time, one unit per tick).
        orders: empty list of Order objects (full order history).
    """
    _GLOBALS.clear()
    _GLOBALS.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "running_state": True,
            "tick": 0,
            "orders": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Value to store.
    """
    _GLOBALS[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _GLOBALS.get(key, default)


_init()
