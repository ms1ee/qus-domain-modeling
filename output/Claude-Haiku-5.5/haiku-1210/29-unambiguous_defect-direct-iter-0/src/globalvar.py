"""Process-wide storage for shared simulation state.

All shared values live in one dictionary. Calling ``_init()`` resets every
value to its default. The key ``"riders"`` holds ``list[Rider]``.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values."""
    _store.clear()
    _store["funds"] = 0
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["time"] = 0
    _store["orders"] = []


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Variable name.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Fetch a value by key.

    Args:
        key: Variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
