"""Process-wide key/value store acting as the simulator's global variable table.

Keys used by the program:
    funds, riders (list of Rider), rider_id_counter, running_state,
    tick, orders (list of Order).
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable table to its default empty state.

    The ``riders`` key is always present and holds an empty list.
    """
    global _global_dict
    _global_dict = {"riders": []}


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
