"""Process-wide global variable store shared by all simulator modules.

The store is a simple dictionary wrapped by ``set_value`` / ``get_value``.
Key ``"riders"`` holds ``list[Rider]``; key ``"orders"`` holds the order
history; key ``"time"`` holds the current simulated tick; key ``"system"``
holds the active ``SystemManager``.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and install the default keys.

    Default values:
        riders: empty list (dynamic rider resources)
        orders: empty list (order history)
        time:   0 (simulated tick counter)
        system: None (filled in by ``system.init_system``)
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "time": 0,
        "system": None,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` when absent.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


# Initialise the store on import so that all modules can be used directly.
_init()
