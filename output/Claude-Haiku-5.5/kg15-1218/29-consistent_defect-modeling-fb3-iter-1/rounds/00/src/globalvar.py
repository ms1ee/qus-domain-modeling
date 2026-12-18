"""Process-wide key/value store shared by the dispatch modules.

The store holds the mutable global state of the simulation: system funds,
the rider list, the rider ID counter, the running flag and the simulated
clock. Call ``_init()`` to reset every value to its default.
"""

from typing import Any, Dict

from config import CONFIG

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to default values.

    Funds start at the configured initial value, the rider list is empty,
    the rider ID counter is 0, the system is running and the clock is 0.
    """
    global _global_dict
    _global_dict = {
        "funds": CONFIG["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_time": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Fetch a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
