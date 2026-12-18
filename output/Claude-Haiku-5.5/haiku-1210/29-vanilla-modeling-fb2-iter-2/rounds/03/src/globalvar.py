"""Process-wide key/value store shared between simulator modules.

Keys used by the program:
    "riders"       -> list[Rider]   the live rider list (CRUD managed by SystemManager)
    "current_tick" -> int           the current simulated time step
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default contents.

    The rider list is created empty and the simulated clock starts at tick 0.
    """
    global _global_dict
    _global_dict = {"riders": [], "current_tick": 0}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` when missing.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` has not been set.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
