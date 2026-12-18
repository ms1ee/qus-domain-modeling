"""Global variable storage shared by the dispatch system modules.

The store is a module-level dictionary.  Calling ``_init()`` resets it to the
default values defined by the PRD: system funds 1000, an empty rider list,
rider ID counter 0, running state True and simulated tick 0.
"""

from typing import Any

_global_dict = {}


def _init():
    """Reset the global store to its default values."""
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_id_counter": 0,
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if missing.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or the default.
    """
    return _global_dict.get(key, default)


def increment(key: str, delta: int = 1) -> int:
    """Increase an integer global by ``delta`` and return the new value.

    Args:
        key: Name of the integer global variable.
        delta: Amount to add.

    Returns:
        The updated value.
    """
    new_value = int(_global_dict.get(key, 0)) + delta
    _global_dict[key] = new_value
    return new_value


_init()
