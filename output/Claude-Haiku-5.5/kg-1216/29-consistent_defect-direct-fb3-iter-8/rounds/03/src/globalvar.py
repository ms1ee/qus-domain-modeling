"""Global variable store shared by the dispatch simulator.

The store is a plain dictionary wrapped with helper functions so that
modules can share state (for example the rider list stored under the key
``"riders"``) without importing each other's internals.
"""

from typing import Any, Dict, List, Optional

_store: Optional[Dict[str, Any]] = None


def _init() -> None:
    """(Re)initialise the global store with its default keys.

    Calling this function discards all previously stored values.
    """
    global _store
    _store = {"riders": [], "tick": 0, "running": True}


def _ensure() -> Dict[str, Any]:
    """Return the underlying dictionary, initialising it on first use."""
    global _store
    if _store is None:
        _init()
    return _store  # type: ignore[return-value]


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _ensure()[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if absent.

    Args:
        key: Name of the global variable.
        default: Fallback value when the key does not exist.

    Returns:
        The stored value or the default.
    """
    return _ensure().get(key, default)


def get_list(key: str) -> List[Any]:
    """Return the list stored under ``key``, creating an empty one if needed.

    Args:
        key: Name of a list-valued global variable.

    Returns:
        The live list object stored in the global store.
    """
    store = _ensure()
    if store.get(key) is None:
        store[key] = []
    return store[key]
