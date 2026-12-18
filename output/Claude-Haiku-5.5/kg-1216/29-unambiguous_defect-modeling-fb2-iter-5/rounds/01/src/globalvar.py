"""Global variable store shared across the dispatch simulator.

The store is a simple module-level dictionary. Keys used by the system:

* ``"riders"``: ``list[Rider]`` - all currently employed riders.
* ``"orders"``: ``list[Order]`` - every order created in this session.
* ``"funds"``: ``int`` - current system fund balance (may be negative).
* ``"rider_id_counter"``: ``int`` - last issued rider identifier.
* ``"is_running"``: ``bool`` - controls the main simulation loop.
* ``"current_tick"``: ``int`` - current simulated time.
* ``"delivery_fee"``: ``int`` - income credited per delivered order.
"""

from __future__ import annotations

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Creates empty rider and order lists and sets the counters and flags to
    their startup values.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "delivery_fee": 30,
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
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
