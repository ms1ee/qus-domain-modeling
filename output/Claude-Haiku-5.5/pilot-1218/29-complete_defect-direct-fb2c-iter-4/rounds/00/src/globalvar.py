"""Process-wide key/value store shared by the dispatch simulator modules.

The store holds the global system variables described in the PRD, such as
system funds, the rider list (key ``"riders"``), the rider ID counter,
the running flag and the simulated clock.
"""

from typing import Any, Optional

_store: dict = {}


def _init() -> None:
    """Reset the global store to its default values.

    Existing keys are removed and the default system variables are installed.
    """
    _store.clear()
    _store.update({
        "riders": [],               # list[Rider]
        "rider_id_counter": 0,      # auto-incrementing rider ID source
        "running": True,            # main loop control flag
        "tick": 0,                  # simulated time (one unit per tick)
        "funds": 0,                 # system funds (may be negative)
        "orders": [],               # every order created in this session
        "pending_orders": [],       # orders waiting for a free rider
        "order_fee": 100,           # income earned per completed delivery
        "recruit_threshold": 300,   # funds needed to recruit a rider
        "recruit_cost": 300,        # funds consumed by a recruitment
        "rider_speed": 50,          # default rider speed (units/tick)
        "max_ticks_per_order": 1000,
    })


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Optional[Any] = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is not present.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)


_init()
