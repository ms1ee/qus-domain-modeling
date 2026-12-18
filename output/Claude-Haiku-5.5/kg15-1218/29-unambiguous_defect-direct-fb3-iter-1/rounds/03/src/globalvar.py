"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary kept at module level. Call ``_init()`` once
at startup (``system.init_system()`` does this) to reset every key to its
default value.
"""

from typing import Any, Dict, Optional

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Default keys:
        funds: System fund balance (int, may be negative).
        riders: Dynamic list of Rider objects.
        rider_id_counter: Last issued rider ID (int).
        order_counter: Last issued order ID (int).
        orders: List of every Order created in this session.
        running: Main loop control flag (bool).
        time: Simulated tick counter (int).
        config: Loaded system configuration (dict).
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "funds": 0,
            "riders": [],
            "rider_id_counter": 0,
            "order_counter": 0,
            "orders": [],
            "running": True,
            "time": 0,
            "config": {},
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Optional[Any] = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
