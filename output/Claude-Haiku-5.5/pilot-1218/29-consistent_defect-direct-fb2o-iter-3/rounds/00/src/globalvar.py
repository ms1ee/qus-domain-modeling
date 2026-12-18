"""Global variable storage shared by the dispatch simulator modules.

The module keeps a single dictionary of process-wide values such as the
rider list (key ``"riders"``), the order history, system funds, the rider ID
counter, the running flag and the simulated clock.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable table to its default system values.

    Default values:
        riders: empty list of Rider objects
        orders: empty list of Order objects (order history)
        funds: 1000
        rider_id_counter: 0
        running: True
        tick: 0
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 1000,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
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


# Populate defaults so that the table is usable even before init_system().
_init()
