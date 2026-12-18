"""Process-wide key/value store holding shared simulation state.

Keys used by the program:
    funds (int), rider_id_counter (int), is_running (bool),
    riders (list[Rider]), current_tick (int)
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values."""
    global _global_dict
    _global_dict = {
        "funds": 0,
        "rider_id_counter": 0,
        "is_running": True,
        "riders": [],
        "current_tick": 0,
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
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
