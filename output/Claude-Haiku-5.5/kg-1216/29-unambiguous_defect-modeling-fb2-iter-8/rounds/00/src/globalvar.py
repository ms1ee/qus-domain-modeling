"""Process-wide global variable store.

This module holds shared runtime objects so that other modules can reach them
without creating circular imports. The rider list is stored under the key
``"riders"`` and the simulated clock under the key ``"tick"``.
"""

from typing import Any, Dict

__all__ = ["_init", "set_value", "get_value"]

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        riders: an empty list of Rider objects.
        tick: the simulated time, starting at 0.
        is_running: the main loop flag, True.
    """
    _store.clear()
    _store["riders"] = []
    _store["tick"] = 0
    _store["is_running"] = True


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any object to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
