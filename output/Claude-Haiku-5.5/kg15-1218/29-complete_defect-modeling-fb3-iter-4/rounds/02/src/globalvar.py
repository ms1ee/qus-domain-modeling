"""Process-wide global variable store shared by the simulator modules.

The store is a simple dictionary. ``_init()`` resets it to the default empty
state, and the ``"riders"`` key always holds the live list of ``Rider``
objects managed by the system.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default state.

    The rider list is created as an empty list so that dynamic rider
    management (create / read / update / delete) can start immediately.
    """
    global _global_dict
    _global_dict = {"riders": []}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"`` or ``"funds"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` when the key does not exist.
    """
    return _global_dict.get(key)


_init()
