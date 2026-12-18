"""Global variable storage shared by all dispatch system modules.

The store is a plain dictionary accessed through ``set_value`` and
``get_value``. Calling ``_init()`` resets every key to its default value.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Keys initialised:
        riders: list of Rider objects (dynamic, supports CRUD).
        rider_id_counter: integer used to generate unique rider IDs.
        running: boolean controlling the main loop.
        funds: integer system balance (may be negative).
        tick: simulated time, in ticks.
        orders: list of every Order created.
        pending_orders: orders waiting for a rider to become available.
        order_history: completed Order objects.
        config: system parameter dictionary.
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
            "order_history": [],
            "config": {},
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
