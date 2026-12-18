"""Process-wide variable store shared by the dispatch modules.

The store holds the mutable global state of the simulation: the rider list,
the rider ID counter, system funds, the running flag, the simulated tick
counter and the order registry.
"""

from typing import Any

import config

_store: dict = {}


def _init() -> None:
    """Reset every global variable to its startup default value.

    Rider list starts empty, rider ID counter starts at 0, the running flag is
    True and the simulated tick starts at 0.
    """
    _store.clear()
    _store.update({
        "riders": [],
        "rider_id_counter": 0,
        "funds": int(config.settings["initial_funds"]),
        "running": True,
        "tick": 0,
        "orders": [],
        "order_counter": 0,
    })


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: New value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` when absent.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value.
    """
    return _store.get(key, default)


_init()
