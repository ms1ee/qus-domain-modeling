"""Process-wide key/value store that holds the simulation's global state.

Keys used across the program:
    "riders"          list[Rider]   all riders currently employed
    "funds"           int           system funds (may be negative)
    "rider_id_counter" int          last rider ID handed out
    "is_running"      bool          main loop control flag
    "current_tick"    int           simulated time (ticks elapsed)
    "params"          dict          tunable system parameters
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store to an empty state.

    Called once at system startup before any other module reads globals.
    """
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the global value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
