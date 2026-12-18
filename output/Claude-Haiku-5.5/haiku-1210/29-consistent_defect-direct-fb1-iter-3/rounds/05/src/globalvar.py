"""Global variable store shared by all simulator modules.

The store is a plain dictionary. ``_init`` resets it to the default system
state, while ``set_value`` and ``get_value`` read and write single entries.

Well-known keys:

* ``"riders"`` - list of :class:`rider.Rider` objects.
* ``"funds"`` - integer system funds (may become negative).
* ``"rider_counter"`` - last issued rider identifier.
* ``"running"`` - boolean flag controlling the main loop.
* ``"time"`` - simulated tick counter.
* ``"orders"`` - every order created, in creation order.
* ``"pending_orders"`` - orders waiting for a rider.
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global store to the default system state.

    Sets system funds to 1000, an empty rider list, the rider id counter to
    zero, the running flag to True and the simulated time to zero.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": 1000,
        "rider_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global entry.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global entry.

    Returns:
        The stored value.

    Raises:
        KeyError: If the key has never been set.
    """
    return _global_dict[key]


_init()
