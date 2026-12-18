"""Process-wide key/value store shared by the dispatch simulator modules.

Keys used by the program:
    riders           list[Rider]   active rider list
    orders           list[Order]   all orders created during the session
    rider_id_counter int           last rider ID handed out
    funds            int           system fund balance (may go negative)
    running          bool          main loop control flag
    tick             int           simulated time (one unit per tick)
    config           dict          active system parameters
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """(Re)initialize the global store with default values.

    Calling this function resets every key to its default state.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
