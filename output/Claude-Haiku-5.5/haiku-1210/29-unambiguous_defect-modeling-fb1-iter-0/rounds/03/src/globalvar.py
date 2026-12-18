"""Global variable storage shared across the simulator modules.

The storage is a simple module-level dictionary. Keys used by the program:

* ``"riders"``: ``list[Rider]`` - the live rider list.
* ``"simulated_time"``: ``int`` - the current tick number.
* ``"system"``: ``SystemManager`` - the running system instance.
* ``"order_manager"``: ``OrderManager`` - the order registry.
"""

from typing import Any, Optional

_global_dict: Optional[dict] = None


def _default_values() -> dict:
    """Return a fresh dictionary of default global values."""
    return {
        "riders": [],
        "simulated_time": 0,
    }


def _init() -> None:
    """Reset the global variable storage to its default values.

    This must be called once at system startup. Calling it again clears
    every previously stored value and restores the defaults (an empty
    ``"riders"`` list and simulated time 0).
    """
    global _global_dict
    _global_dict = _default_values()


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    if _global_dict is None:
        _init()
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    The ``"riders"`` key always yields a list (empty if never set).

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    if _global_dict is None:
        _init()
    if key == "riders" and key not in _global_dict:
        _global_dict[key] = []
    return _global_dict.get(key, default)
