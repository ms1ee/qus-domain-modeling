"""Process-wide storage for shared simulator state.

All modules read and write the same dictionary, so the simulator keeps a
single source of truth. The key ``"riders"`` holds a ``list[Rider]``.
"""

from typing import Any, Dict

_CONFIG_KEY = "config"
_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their startup defaults.

    The loaded configuration (key ``"config"``) is preserved so that it can
    be installed before the system is initialised.
    """
    global _store
    preserved_config = _store.get(_CONFIG_KEY)
    _store = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running_state": True,
        "tick": 0,
        _CONFIG_KEY: preserved_config,
    }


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
        default: Returned when the key is absent.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
