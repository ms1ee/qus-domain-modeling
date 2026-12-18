"""Global variable storage shared across the simulator modules.

The storage is a simple module-level dictionary. Keys used by the program:

* ``"riders"``: ``list[Rider]`` - the live rider list.
* ``"simulated_time"``: ``int`` - the current tick number.
* ``"system"``: ``SystemManager`` - the running system instance.
* ``"order_manager"``: ``OrderManager`` - the order registry.
"""

from typing import Any, Optional

_global_dict: Optional[dict] = None


def _init() -> None:
    """Reset the global variable storage to an empty dictionary.

    This must be called once at system startup. Calling it again clears
    every previously stored value.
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


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    if _global_dict is None:
        _init()
    return _global_dict.get(key, default)
