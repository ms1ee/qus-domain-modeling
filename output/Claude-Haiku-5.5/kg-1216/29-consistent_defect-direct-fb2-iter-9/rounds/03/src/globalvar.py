"""Global variable store shared by the simulator modules.

Keys used by the program:
    "riders"           -> list[Rider]
    "funds"            -> int (may be negative)
    "rider_id_counter" -> int (last issued rider id)
    "running"          -> bool (main loop control)
    "tick"             -> int (simulated time)
    "orders"           -> list[Order] (full order history)
    "pending_orders"   -> list[Order] (created but not yet assigned)
"""

from typing import Any, Dict

import constants as c

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default state.

    Called once at system start-up (via ``system.init_system``).
    """
    global _store
    _store = {
        "riders": [],
        "funds": c.INITIAL_FUNDS,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
    }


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


# Make sure the store is always populated, even if init_system is not called.
_init()
