"""Global variable store for the dispatch system.

Holds shared runtime state such as system funds, the rider list, the rider
ID counter, the running flag, the current tick and the order list.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their initial values.

    Also restarts the order ID sequence so that a freshly initialised
    system hands out order IDs starting from 1.
    """
    _store.clear()
    _store.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "is_running": True,
            "current_tick": 0,
            "orders": [],
        }
    )
    from order_model import reset_order_ids
    reset_order_ids(1)


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
