"""Process-wide global variable store shared by all simulator modules.

Keys used by the program:
    system_funds (int)         current system funds, may be negative
    riders (list[Rider])       dynamic roster of riders
    rider_id_counter (int)     last issued rider ID
    system_running (bool)      main loop control flag
    tick (int)                 current simulated time
    orders (list[Order])       every order created in this session
    rider_speed (int)          initial rider speed in units/tick
    recruit_threshold (int)    minimum funds required to recruit
    recruit_cost (int)         funds deducted per recruited rider
"""

from typing import Any

_store: dict = {}


def _init() -> None:
    """Reset every global variable to its default value."""
    _store.clear()
    _store.update({
        "system_funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "system_running": True,
        "tick": 0,
        "orders": [],
        "rider_speed": 10,
        "recruit_threshold": 300,
        "recruit_cost": 500,
    })


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if absent.

    Args:
        key: Global variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or the default.
    """
    return _store.get(key, default)


_init()
