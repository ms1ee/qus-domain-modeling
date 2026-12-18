"""Process-wide key/value store used as the simulator's global state.

The store is a plain dictionary held at module level. ``_init`` resets it
to the documented startup defaults; ``set_value`` and ``get_value`` read and
write individual entries. Recognised keys include:

* ``"riders"``: list of Rider objects (key "riders").
* ``"funds"``: integer system funds.
* ``"rider_id_counter"``: last issued rider ID.
* ``"running"``: boolean main-loop flag.
* ``"time"``: current simulated tick.
* ``"config"``: configuration dictionary.
* ``"grid"``: grid map description.
"""

from __future__ import annotations

from typing import Any

_global_dict: dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its startup defaults.

    Sets system funds to 1000, an empty rider list, the rider ID counter to
    0, the running flag to True, the simulated time to 0 and describes the
    8x8 grid map.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": 1000,
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "grid": {"map_size": 800, "cell_size": 100, "grid_cells": 8},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
