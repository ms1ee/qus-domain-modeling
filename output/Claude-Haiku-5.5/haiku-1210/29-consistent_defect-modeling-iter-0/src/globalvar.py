"""Process-wide key/value store used to share runtime state.

Keys in use:
    "riders"            -> list[Rider]
    "orders"            -> list[Order]
    "system"            -> SystemManager
    "config"            -> Config
    "current_tick"      -> int
    "order_id_counter"  -> int
    "is_running"        -> bool
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and install the default containers.

    Existing values are discarded. The "riders" and "orders" keys are
    re-created as empty lists so that CRUD operations always have a
    container to work with.
    """
    _store.clear()
    _store["riders"] = []
    _store["orders"] = []
    _store["current_tick"] = 0
    _store["order_id_counter"] = 0
    _store["is_running"] = True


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
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
