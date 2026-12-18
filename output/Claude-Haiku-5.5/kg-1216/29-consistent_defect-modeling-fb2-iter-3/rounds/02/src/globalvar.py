"""Global variable store shared by the food delivery dispatch simulator.

The store is a simple module-level dictionary. Keys used by the program:

    "riders"          -> list[Rider]      active rider objects
    "orders"          -> list[Order]      every order created in this session
    "tick"            -> int              current simulated time unit
    "funds"           -> int              system funds (may be negative)
    "rider_id_counter"-> int              last issued rider ID
    "is_running"      -> bool             main loop control flag
"""

_GLOBAL_VARS = {}


def _init():
    """Reset the global variable store to its default values.

    Creates an empty rider list, an empty order history, a tick counter
    starting at zero, and a zero rider ID counter. Funds and the running
    flag are set to neutral defaults here and overwritten by
    ``system.init_system``.
    """
    _GLOBAL_VARS.clear()
    _GLOBAL_VARS["riders"] = []
    _GLOBAL_VARS["orders"] = []
    _GLOBAL_VARS["tick"] = 0
    _GLOBAL_VARS["funds"] = 0
    _GLOBAL_VARS["rider_id_counter"] = 0
    _GLOBAL_VARS["is_running"] = False


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _GLOBAL_VARS[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _GLOBAL_VARS.get(key, default)


_init()
