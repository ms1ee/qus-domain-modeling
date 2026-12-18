"""Process-wide variable store shared by all simulator modules.

The store is a simple dictionary. ``_init`` resets it to the default values
and ``set_value``/``get_value`` read and write individual entries.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Configuration parameters (funds thresholds, rider speed, ...) are added
    later by ``system.init_system`` after the configuration file is loaded.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],               # list[Rider]
            "rider_id_counter": 0,      # auto-incrementing rider ID
            "running_state": True,      # main loop control flag
            "funds": 0,                 # system funds (may be negative)
            "current_tick": 0,          # simulated time
            "orders": [],               # list[Order], all orders ever created
            "pending_orders": [],       # list[Order] waiting for a rider
            "order_id_counter": 0,      # auto-incrementing order ID
            "system_manager": None,     # SystemManager instance
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)
