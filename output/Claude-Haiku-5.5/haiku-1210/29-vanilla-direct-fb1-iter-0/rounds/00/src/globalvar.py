"""Global variable storage shared by the simulator modules.

Keys used by the program:
    "funds"            int          system fund balance (may be negative)
    "riders"           list[Rider]  dynamic rider list
    "rider_id_counter" int          last issued rider id
    "running"          bool         main loop control flag
    "time"             int          current simulation tick
    "orders"           list[Order]  every order ever created
    "pending_orders"   list[Order]  orders not yet assigned to a rider
    "order_id_counter" int          last issued order id
"""

import constants as C

_global_dict = {}


def _init():
    """Reset every global variable to its initial value."""
    global _global_dict
    _global_dict = {
        "funds": C.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
        "order_id_counter": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
