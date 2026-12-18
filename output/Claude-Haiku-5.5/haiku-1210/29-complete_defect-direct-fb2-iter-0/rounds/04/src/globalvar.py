"""Process-wide variable store shared by the dispatch simulator modules.

Keys used by the program:
    "riders"            -> list[Rider]      active rider objects
    "orders"            -> list[Order]      every order created in this run
    "pending_orders"    -> list[Order]      orders waiting for a free rider
    "rider_id_counter"  -> int              last rider ID handed out
    "funds"             -> int              system funds (may be negative)
    "tick"              -> int              current simulated time
    "running"           -> bool             main loop control flag
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Riders list starts empty, the rider ID counter starts at 0, the system
    is marked as running and the simulated clock starts at tick 0.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "orders": [],
            "pending_orders": [],
            "rider_id_counter": 0,
            "funds": 0,
            "tick": 0,
            "running": True,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key`` or ``None`` if absent.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None``.
    """
    return _store.get(key)


_init()
