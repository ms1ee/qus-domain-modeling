"""Process-wide global variable store.

All shared runtime state (rider list, order list, funds, simulated tick,
running flag, configuration) lives in one dictionary so that the system
manager, riders, orders and the display layer can share it without
circular imports. Call :func:`_init` to reset every variable to its
default value.
"""

from __future__ import annotations

from typing import Any

_GLOBAL_VARS: dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values.

    Defaults:
        riders: empty list of Rider objects.
        rider_id_counter: 0, used to generate unique rider IDs.
        orders: empty list of Order objects (history and active orders).
        order_id_counter: 0, used to generate unique order IDs.
        funds: 0 (integer, may become negative).
        running: True, controls the main loop.
        tick: 0, the simulated time unit counter.
        config: empty dict, replaced by the system configuration at start-up.
    """
    _GLOBAL_VARS.clear()
    _GLOBAL_VARS.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "orders": [],
            "order_id_counter": 0,
            "funds": 0,
            "running": True,
            "tick": 0,
            "config": {},
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _GLOBAL_VARS[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _GLOBAL_VARS.get(key, default)


_init()
