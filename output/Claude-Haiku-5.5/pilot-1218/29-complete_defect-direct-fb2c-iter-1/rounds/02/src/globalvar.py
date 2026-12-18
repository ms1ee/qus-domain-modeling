"""Global variable store shared by the dispatch system modules.

The store is a plain dictionary keyed by string names. The key ``"riders"``
holds a ``list[Rider]``. Calling :func:`_init` resets every value to its
default, which is done automatically when the module is first imported.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Defaults:
        riders: empty list.
        rider_id_counter: 0.
        running: True (controls the main loop).
        funds: 0.
        tick: 0 (simulated time).
        orders / pending_orders / order_counter: empty / empty / 0.
        config: empty dict (filled by ``system.init_system``).
        system: None (the active SystemManager).
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "funds": 0,
            "tick": 0,
            "orders": [],
            "pending_orders": [],
            "order_counter": 0,
            "config": {},
            "system": None,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)


_init()
