"""Global variable store shared by the simulator modules.

The store is a simple module-level dictionary. Keys used by the program:

* ``"riders"``: list of Rider objects
* ``"orders"``: list of Order objects
* ``"funds"``: system funds (int, may be negative)
* ``"rider_id_counter"``: last issued rider id (int)
* ``"is_running"``: main loop control flag (bool)
* ``"current_tick"``: simulated time (int)
* ``"system"``: the SystemManager instance
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Creates an empty rider list, a zeroed rider id counter, a running
    flag set to True, and simulated time set to tick 0.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global value.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is not present.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


_init()
