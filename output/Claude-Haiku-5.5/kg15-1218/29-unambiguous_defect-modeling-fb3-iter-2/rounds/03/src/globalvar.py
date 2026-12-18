"""Process-wide key/value store used to share simulation state between modules.

Well-known keys:
    "riders"       -> list[Rider]  every rider currently in service
    "orders"       -> list[Order]  every order created in this session
    "current_tick" -> int          the simulated clock (one unit per tick)
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """(Re)initialise the global store with empty default values."""
    global _global_dict
    _global_dict = {"riders": [], "orders": [], "current_tick": 0}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
