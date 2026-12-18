"""Process-wide shared state for the food delivery dispatch simulator.

Values live in a module-level dictionary so that every module can share the
rider list, system funds, tick counter and running flag without passing
references around.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Initialise (or reset) the global storage with default values.

    Must be called once at startup before other modules read or write values.
    Calling it again resets every key to its default.
    """
    global _global_dict
    _global_dict = {
        "funds": 0,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "riders": [],
        "orders": [],
        "config": {},
    }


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
        The stored value, or ``default`` if the key is absent.
    """
    return _global_dict.get(key, default)


_init()
