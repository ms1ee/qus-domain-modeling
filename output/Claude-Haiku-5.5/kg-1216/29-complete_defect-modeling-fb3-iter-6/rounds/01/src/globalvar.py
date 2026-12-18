"""Process-wide global variable store used by the dispatch simulator.

The store keeps shared runtime state (funds, riders, tick counter, running
flag, configuration) so that modules can exchange data without circular
imports.
"""

from copy import deepcopy
from typing import Any, Optional

_DEFAULT_CONFIG = {
    "map_size": 800,
    "cell_size": 100,
    "grid_size": 8,
    "initial_funds": 300,
    "hire_threshold": 300,
    "hire_cost": 300,
    "order_fee": 100,
    "rider_speed": 10,
    "max_orders_per_rider": 3,
    "load_penalty": 100,
    # Riders spawn at the map origin, an intersection on the street grid.
    "spawn_x": 0,
    "spawn_y": 0,
}

_store = {}


def _init():
    """Reset the global store to its default values.

    Sets an empty rider list, rider and order id counters at zero, the
    running flag to True, the simulated tick to zero, funds to zero and
    loads the default configuration.
    """
    _store.clear()
    _store.update(
        {
            "funds": 0,
            "riders": [],
            "rider_id_counter": 0,
            "order_id_counter": 0,
            "is_running": True,
            "current_tick": 0,
            "config": deepcopy(_DEFAULT_CONFIG),
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Optional[Any] = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


def get_config(key: str, default: Optional[Any] = None) -> Any:
    """Return a configuration parameter.

    Args:
        key: Configuration key such as ``"rider_speed"``.
        default: Value returned when the key is not configured.

    Returns:
        The configured value or ``default``.
    """
    return _store.get("config", {}).get(key, default)


_init()
