"""Process-wide key/value store shared by the simulator modules.

Keys used by the program:
    funds             -- system funds (int, may be negative)
    riders            -- list[Rider] of active riders
    rider_id_counter  -- last issued rider id (int)
    running           -- main loop flag (bool)
    tick              -- current simulated time (int)
    orders            -- list[Order] with full order history
"""

from typing import Any

from config import INITIAL_FUNDS

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store to its initial values.

    Called on import and again by ``system.init_system``.
    """
    global _global_dict
    _global_dict = {
        "funds": INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global value.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        Any: The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
