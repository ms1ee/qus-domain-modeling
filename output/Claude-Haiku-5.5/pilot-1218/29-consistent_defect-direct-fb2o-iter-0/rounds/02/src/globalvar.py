"""Process-wide global variable store.

Values are kept in a module-level dictionary. The key ``"riders"`` holds the
``list[Rider]`` of the running system.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and create the default entries."""
    global _global_dict
    _global_dict = {}
    _global_dict["riders"] = []
    _global_dict["tick"] = 0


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
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
