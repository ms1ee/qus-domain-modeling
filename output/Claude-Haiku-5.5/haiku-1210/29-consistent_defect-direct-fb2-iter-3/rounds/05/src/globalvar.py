"""Global variable registry shared by the dispatch simulator modules.

The registry is a simple key/value store. ``_init()`` resets it to the
default system state, ``set_value`` writes an entry and ``get_value`` reads
an entry. The key ``"riders"`` holds the list of ``Rider`` objects.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global registry to its default system state.

    Default values:
        funds: 1000 (system funds, may become negative)
        riders: [] (dynamic list of Rider objects)
        rider_id_counter: 0 (auto-increment source for rider IDs)
        running: True (main loop control flag)
        tick: 0 (simulated time)
        orders: [] (all orders ever created, kept as history)
        pending_orders: [] (orders waiting for a rider)
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global registry.

    Args:
        key: Registry key.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Registry key.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
