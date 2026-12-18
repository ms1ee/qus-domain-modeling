"""Process-wide key/value store shared by the dispatch modules.

Keys used by the program:
    "riders"           -> list[Rider]
    "orders"           -> list[Order]
    "funds"            -> int (may be negative)
    "rider_id_counter" -> int (auto-incrementing rider ID source)
    "running"          -> bool (main loop control)
    "tick"             -> int (simulated time)
"""

from typing import Any, Dict, Optional

_global_dict: Optional[Dict[str, Any]] = None


def _init() -> None:
    """Create (or reset) the global storage with empty default values.

    Calling this function discards any previously stored values.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
    }


def _ensure_initialized() -> None:
    """Initialize the storage lazily if ``_init`` has not been called yet."""
    if _global_dict is None:
        _init()


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _ensure_initialized()
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    _ensure_initialized()
    return _global_dict.get(key, default)
