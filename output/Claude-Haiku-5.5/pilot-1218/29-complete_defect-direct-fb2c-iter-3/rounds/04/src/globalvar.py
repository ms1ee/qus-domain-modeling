"""Process-wide variable store shared by the dispatch modules.

The store holds the global state of the simulator: system funds, the rider
list, the rider ID counter, the running flag, the simulated tick counter and
the order history. Values are accessed through :func:`set_value` and
:func:`get_value` so that every module sees the same state.
"""

from typing import Any

_store: dict = {}


def _init() -> None:
    """Reset the global store to its default values.

    Called on import and by :func:`system.init_system` to start a fresh run.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],            # list[Rider]
            "rider_id_counter": 0,   # last issued rider ID
            "funds": 0,              # integer, may be negative
            "running": True,         # main-loop control flag
            "tick": 0,               # simulated time
            "orders": [],            # full order history
            "pending_orders": [],    # orders waiting for a rider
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
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
