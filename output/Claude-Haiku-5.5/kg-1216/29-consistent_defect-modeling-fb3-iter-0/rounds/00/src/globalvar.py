"""Process-wide key/value store shared by the simulator modules.

The store replaces ad-hoc module-level globals so that every subsystem reads
and writes the same system state through one explicit interface.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the store to its default empty layout.

    Creates the containers every module expects to exist: the rider list,
    the order history and the scalar counters.
    """
    _store.clear()
    _store["riders"] = []
    _store["orders"] = []
    _store["funds"] = 0
    _store["riderIdCounter"] = 0
    _store["isRunning"] = False
    _store["currentTick"] = 0
    _store["config"] = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global entry, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``, or ``None`` if absent.

    Args:
        key: Name of the global entry.

    Returns:
        The stored object or ``None``.
    """
    return _store.get(key)


_init()
