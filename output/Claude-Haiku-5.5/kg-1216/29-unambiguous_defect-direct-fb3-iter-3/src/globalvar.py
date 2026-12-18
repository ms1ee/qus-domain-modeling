"""Process-wide variable store shared by all simulator modules.

All mutable system state (funds, riders, orders, tick counter, running flag)
lives in a single module-level dictionary so that modules can share it
without creating circular imports.

Key "riders" holds a list of Rider objects.
"""

from __future__ import annotations

from typing import Any

import config

_store: dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its startup defaults.

    Sets the system funds from the configured initial amount, creates an
    empty rider list, sets the rider ID counter to 0, marks the system as
    running, and starts the simulated clock at tick 0.
    """
    _store.clear()
    _store.update(
        {
            "funds": int(config.PARAMS["initial_funds"]),
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
            "system_manager": None,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
