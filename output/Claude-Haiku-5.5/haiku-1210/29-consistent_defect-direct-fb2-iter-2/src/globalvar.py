"""Process-wide key/value store shared by the dispatch modules.

Keys used by the system:
    "riders"          list[Rider]   riders currently in service
    "orders"          list[Order]   every order created in this session
    "pending_orders"  list[Order]   orders waiting for a rider assignment
    "tick"            int           current simulated time (units of ticks)
    "system"          SystemManager the running system manager
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default contents.

    Creates the empty rider and order containers and sets the simulated
    clock to zero.
    """
    _global_dict.clear()
    _global_dict["riders"] = []
    _global_dict["orders"] = []
    _global_dict["pending_orders"] = []
    _global_dict["tick"] = 0


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any object to store.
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


_init()
