"""Global variable storage shared across the food delivery dispatch simulator.

The store is a module-level dictionary that is reset by ``_init()``. The
``set_value`` and ``get_value`` functions are the only sanctioned accessors.

Well-known keys:
    riders            -- list[Rider]: dynamic rider roster
    rider_id_counter  -- int: last rider ID handed out (auto-increment)
    running           -- bool: controls the main command loop
    funds             -- int: system fund balance (may be negative)
    tick              -- int: current simulated time unit
    orders            -- list[Order]: order history
    pending_orders    -- list[Order]: orders waiting for a rider
    config            -- dict: system parameters
"""

from typing import Any

_store: dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default state.

    Defaults: empty rider list, rider ID counter 0, running flag True,
    funds 0, tick 0, empty order lists and an empty configuration.
    """
    global _store
    _store = {
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "funds": 0,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` when the key does not exist.
    """
    return _store.get(key)


_init()
