"""Global variable storage for the food delivery dispatch simulator.

This module keeps the shared runtime state (riders, funds, tick counter,
order history and configuration) in a single dictionary so that every other
module can read and update it through ``get_value`` and ``set_value``.
"""

from __future__ import annotations

import copy
from typing import Any

DEFAULT_CONFIG: dict[str, int] = {
    "initial_funds": 300,
    "rider_hire_threshold": 300,
    "rider_hire_cost": 300,
    "rider_speed": 10,
    "rider_spawn_x": 400,
    "rider_spawn_y": 400,
    "order_fee": 120,
    "load_penalty": 200,
    "max_wait_ticks": 3,
    "max_trail_length": 200,
    "max_log_length": 5000,
    "max_delivery_ticks": 5000,
}

_store: dict[str, Any] = {}


def _init() -> dict[str, Any]:
    """Reset all global variables to their default values.

    Default values:
        riders: empty list of Rider objects.
        rider_id_counter: 0.
        funds: 0 (system.init_system sets the configured initial funds).
        running: True.
        tick: 0 (simulated time).
        order_counter: 0.
        orders: empty list of Order objects (full history).
        config: a copy of DEFAULT_CONFIG.

    Returns:
        The freshly initialised global store dictionary.
    """
    global _store
    _store = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "order_counter": 0,
        "orders": [],
        "config": copy.deepcopy(DEFAULT_CONFIG),
    }
    return _store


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
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)


_init()
