"""Process-wide global variable store.

The dispatch system keeps its shared runtime state (system funds, rider list,
rider ID counter, running flag, simulated time, ...) in a single dictionary so
that every module can access it without circular imports.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to an empty dictionary.

    Must be called once during system start-up before any value is stored.
    """
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
