"""Process-wide key/value store used to share simulation state between modules.

Keys used by the program:
    "riders":        list[Rider]        all riders currently managed by the system
    "orders":        list[Order]        all orders created in this session
    "time":          int                current simulation tick
    "system":        SystemManager      the system manager instance
    "order_manager": OrderManager       the order manager instance
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store and create the default containers.

    Creates the empty rider list, the empty order list and sets the
    simulation clock to tick 0.
    """
    global _global_dict
    _global_dict = {"riders": [], "orders": [], "time": 0}


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
