"""Process-wide key/value store for simulator runtime state.

The store holds shared variables such as system funds, the rider list, the
rider ID counter, the running flag, the simulated clock and the order history.
Modules access this state through :func:`get_value` and :func:`set_value`, so
no module needs to import another module's internal variables.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Keys set by this function:
        funds: System funds (int, may become negative). Starts at 1000.
        riders: List of Rider objects (dynamic, supports CRUD).
        rider_id_counter: Last issued rider ID (int, auto-incrementing).
        running: Boolean controlling the main loop.
        tick: Current simulated time (int, one unit per tick).
        orders: List of every Order created during the session.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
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
