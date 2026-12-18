"""Process-wide global variable store for the food delivery dispatch simulator.

The store is a simple module-level dictionary. Values are read and written
through :func:`get_value` and :func:`set_value`. The key ``"riders"`` holds a
``list[Rider]`` and is shared by the system, order and display modules.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Initialise the global variable store with the startup defaults.

    Resets every key to its default value. Calling this function discards
    any previously stored state.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global variable store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _global_dict.get(key)


_init()
