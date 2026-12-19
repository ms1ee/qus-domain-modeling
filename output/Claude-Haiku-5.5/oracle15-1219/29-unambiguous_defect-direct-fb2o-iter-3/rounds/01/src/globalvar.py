"""Global variable store shared by the dispatch system modules.

The store is a simple key/value dictionary. The key ``"riders"`` holds the
list of ``Rider`` objects; other keys hold system funds, the rider ID
counter, the running flag, the simulated clock tick, and the order list.
"""

from __future__ import annotations

from typing import Any, Dict

from config import SETTINGS

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its startup defaults.

    Sets system funds to the configured initial amount, an empty rider list,
    the rider ID counter to 0, the running state to True, the simulated clock
    to tick 0, and an empty order list.
    """
    global _store
    _store = {
        "riders": [],
        "funds": int(SETTINGS["initial_funds"]),
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a value from the global store.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
