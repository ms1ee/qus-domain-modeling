"""Global variable store shared by the food delivery dispatch modules.

Keys used by the system:
    funds (int)               -- system fund balance, may go negative
    riders (list[Rider])      -- dynamic list of rider objects
    rider_id_counter (int)    -- last issued rider ID
    running (bool)            -- main loop control flag
    tick (int)                -- current simulated time (units of ticks)
    orders (list[Order])      -- full order history
    pending_orders (list[Order]) -- orders waiting for a rider
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its default value.

    The dictionary object itself is kept, so references obtained earlier
    remain valid after a reset.
    """
    _global_dict.clear()
    _global_dict["funds"] = 1000
    _global_dict["riders"] = []
    _global_dict["rider_id_counter"] = 0
    _global_dict["running"] = True
    _global_dict["tick"] = 0
    _global_dict["orders"] = []
    _global_dict["pending_orders"] = []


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
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


# Populate default values when the module is first imported.
_init()
