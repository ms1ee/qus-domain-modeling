"""Global variable store for the dispatch simulator.

Keeps shared runtime state (funds, riders, orders, simulated time, running
flag, rider ID counter) in a single dictionary so that modules can exchange
state without circular imports.

Keys used by the system:
    "funds"            -- integer system funds (may be negative)
    "riders"           -- list[Rider] of active riders
    "rider_id_counter" -- last issued rider ID
    "running"          -- bool controlling the main loop
    "time"             -- current simulated tick
    "orders"           -- list[Order] with every order ever created
"""

_global_dict = {}


def _init():
    """(Re)initialise the global store with default values.

    Any previously stored values are discarded.
    """
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Retrieve a global variable.

    Args:
        key (str): Name of the global variable.

    Returns:
        The stored value.

    Raises:
        KeyError: If the key has never been set.
    """
    return _global_dict[key]


def current_time():
    """Return the current simulated tick.

    Returns:
        int: The value of the "time" key, or 0 if unset.
    """
    return _global_dict.get("time", 0)


_init()
