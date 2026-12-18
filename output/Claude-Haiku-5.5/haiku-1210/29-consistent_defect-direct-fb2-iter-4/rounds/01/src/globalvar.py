"""Global variable store shared across the dispatch system modules.

Keys used by the program:
    "funds"            -- integer system funds
    "riders"           -- list of Rider objects
    "rider_id_counter" -- last issued rider ID
    "order_counter"    -- last issued order ID
    "orders"           -- list of all Order objects
    "running"          -- boolean main-loop flag
    "time"             -- simulated tick counter
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its default empty state.

    Creates the container keys that every other module expects to exist.
    """
    global _global_dict
    _global_dict = {}
    _global_dict["riders"] = []
    _global_dict["orders"] = []


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key is not set.
    """
    return _global_dict.get(key, default)


_init()
