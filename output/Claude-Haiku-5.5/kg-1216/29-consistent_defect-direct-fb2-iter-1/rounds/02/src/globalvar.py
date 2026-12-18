"""Process-wide global variable store.

This module provides a tiny key/value registry used by the rest of the
simulator to share system-level state (funds, rider list, ID counters,
running flag, simulated time, and so on) without passing objects through
every function call.
"""

from typing import Any, Optional

_global_dict: Optional[dict] = None


def _init() -> None:
    """Reset the global variable store to an empty dictionary.

    Must be called once during system startup. Calling it again discards
    all previously stored values.
    """
    global _global_dict
    _global_dict = {}


def _ensure_initialized() -> None:
    """Lazily initialise the store if ``_init`` has not been called yet."""
    if _global_dict is None:
        _init()


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (e.g. ``"riders"``).
        value: Any Python object to store.
    """
    _ensure_initialized()
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` has never been set.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    _ensure_initialized()
    return _global_dict.get(key, default)
