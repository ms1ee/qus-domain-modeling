"""Global variable store shared by the dispatch simulator modules.

The store is a simple process-wide dictionary.  ``_init`` resets every
variable to its default value and is called by ``system.init_system``.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values.

    Defaults:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        is_running: True
        current_tick: 0
        orders: empty list
        order_id_counter: 0
    """
    _store.clear()
    _store["funds"] = 1000
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["is_running"] = True
    _store["current_tick"] = 0
    _store["orders"] = []
    _store["order_id_counter"] = 0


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
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _store.get(key, default)


_init()
