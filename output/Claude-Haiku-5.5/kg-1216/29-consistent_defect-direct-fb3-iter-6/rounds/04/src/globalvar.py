"""Global variable store shared across the dispatch simulator.

The store is a simple module-level dictionary. ``_init()`` resets it, while
``set_value`` / ``get_value`` read and write individual keys. The rider list
is stored under the key ``"riders"``.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to an empty dictionary."""
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)
