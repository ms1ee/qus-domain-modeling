"""Global variable store shared across the dispatch system.

The store is a simple dictionary keyed by string names. Well-known keys:

    funds            -- system funds (int, may be negative)
    riders           -- list of Rider objects (key "riders")
    rider_id_counter -- last rider ID handed out (int)
    running          -- main loop control flag (bool)
    tick             -- current simulated time (int)
    orders           -- list of all Order objects (history included)
    pending_orders   -- list of Order objects not yet assigned to a rider
"""

from typing import Any

_store: dict = {}


def _init() -> None:
    """Reset the global store to its default values.

    Called by ``system.init_system()`` on startup. Safe to call repeatedly.
    """
    _store.clear()
    _store.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
            "pending_orders": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if absent.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


# Ensure the store always has its defaults, even if _init() is not called.
_init()
