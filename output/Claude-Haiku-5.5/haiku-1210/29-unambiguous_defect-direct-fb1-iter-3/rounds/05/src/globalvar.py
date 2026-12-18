"""Global variable storage shared across the dispatch simulator.

The store is a simple module-level dictionary. Call ``_init()`` once at
startup to reset it, then use ``set_value`` / ``get_value`` to read and
write shared state such as funds, riders, orders and the simulation tick.
"""

from typing import Any, Optional

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store and create the default entries.

    The rider list is always present under the key ``"riders"``.
    """
    global _global_dict
    _global_dict = {}
    _global_dict["riders"] = []


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (for example ``"funds"``).
        value: Value to store. For ``"riders"`` this is a list of Rider.
    """
    _global_dict[key] = value


def get_value(key: str, default: Optional[Any] = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
