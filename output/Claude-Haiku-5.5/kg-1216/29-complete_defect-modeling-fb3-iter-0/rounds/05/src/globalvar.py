"""Process-wide global variable storage.

Shared runtime state (funds, riders, orders, current tick, configuration)
is kept in a single dictionary so that modules can exchange data without
circular imports.
"""

from typing import Any, Dict, List, Optional

_global_dict: Optional[Dict[str, Any]] = None


def _init() -> None:
    """Create (or reset) the global variable dictionary.

    Calling this function clears every previously stored value.
    """
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    if _global_dict is None:
        _init()
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` when the key does not exist.
    """
    if _global_dict is None:
        _init()
    return _global_dict.get(key)


def get_list(key: str) -> List[Any]:
    """Return the list stored under ``key``, creating it when missing.

    Args:
        key: Name of the global list variable.

    Returns:
        The live list object stored in the global dictionary.
    """
    value = get_value(key)
    if value is None:
        value = []
        set_value(key, value)
    return value
