"""Process-wide global variable store shared by the dispatch modules.

The store is a simple dictionary. Keys used by the program include:
    "riders"        -> list[Rider]   the active rider list
    "current_tick"  -> int           the simulation clock
    "system"        -> SystemManager the running system manager
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to an empty state.

    Called once by ``system.init_system`` before any other module reads
    or writes global values.
    """
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: The name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: The name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
