"""Process-wide key/value store shared between modules.

The store holds global simulation resources such as the rider list
(key ``"riders"``) and the current simulated time (key ``"simulated_time"``).
"""

from __future__ import annotations

from typing import Any

_global_dict: dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and create the default entries.

    After this call the key ``"riders"`` maps to an empty list and the key
    ``"simulated_time"`` is set to zero.
    """
    global _global_dict
    _global_dict = {"riders": [], "simulated_time": 0}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global entry.
        value: Object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global entry.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
