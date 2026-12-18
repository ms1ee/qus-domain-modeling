"""Global variable store for the food delivery dispatch simulator.

The store is a simple module-level dictionary. ``_init()`` resets it to the
system defaults and must be called before the simulation starts. Keys used
across the program:

- ``system_funds``: integer balance (may be negative).
- ``riders``: list of ``Rider`` objects.
- ``rider_id_counter``: last issued rider ID.
- ``system_running``: boolean controlling the main loop.
- ``tick``: current simulated time (integer).
- ``order_counter``: last issued order ID.
- ``pending_orders``: orders waiting for a rider.
- ``orders``: full order history (all orders ever created).
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable table to the default system state.

    Sets system funds to 1000, an empty rider list, rider ID counter to 0,
    the running flag to True, the simulated clock to 0 and empty order lists.
    """
    global _global_dict
    _global_dict = {
        "system_funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "system_running": True,
        "tick": 0,
        "order_counter": 0,
        "pending_orders": [],
        "orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
