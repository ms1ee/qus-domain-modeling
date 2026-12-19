"""Process-wide global variable store used by the dispatch system.

The store is a plain dictionary. ``_init()`` resets it to default values and
is invoked automatically by ``system.init_system()``.
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store to its default values."""
    global _global_dict
    _global_dict = {
        "riders": [],              # list[Rider]
        "rider_id_counter": 0,     # auto-incrementing rider id source
        "funds": 0,                # system funds (may be negative)
        "running_state": True,     # main loop control flag
        "simulated_time": 0,       # current tick
        "order_id_counter": 0,     # auto-incrementing order id source
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Variable name.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Variable name.
        default: Value returned when the key is absent.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
