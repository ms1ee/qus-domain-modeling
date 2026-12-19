"""Process-wide variable store shared by the dispatch modules.

Keys used by the program:

* ``"funds"``: int, system funds (may be negative).
* ``"riders"``: list of :class:`rider.Rider`.
* ``"rider_id_counter"``: int, last issued rider id.
* ``"running"``: bool, controls the main loop.
* ``"current_tick"``: int, simulated time.
* ``"orders"``: list of :class:`order_model.Order` (order history).
"""

from __future__ import annotations

from typing import Any, Dict

import config

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values."""
    global _global_vars
    _global_vars = {
        "funds": config.SETTINGS["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "current_tick": 0,
        "orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Variable name.
        value: Any Python object to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Variable name.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _global_vars.get(key, default)


_init()
