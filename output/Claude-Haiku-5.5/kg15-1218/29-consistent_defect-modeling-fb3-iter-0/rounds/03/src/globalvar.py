"""Global variable store shared across the dispatch simulator.

The store is a plain dictionary accessed through ``set_value`` and
``get_value``. It holds system-wide runtime state such as the funds balance,
the rider roster (key ``"riders"``), the rider ID counter, the running flag,
and the simulated clock.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the system's startup defaults.

    Sets funds to 1000, an empty rider list, the rider ID counter to 0,
    the running state to True, and the simulated time to 0.
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "simulated_time": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable (for example ``"riders"``).
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
