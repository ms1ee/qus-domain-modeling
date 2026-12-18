"""Global variable storage shared by the dispatch simulator modules.

The store is a simple module-level dictionary. Call ``_init()`` to reset it
to the default system values before use.

Keys used across the program:
    funds (int): System fund balance, may be negative.
    riders (list[Rider]): Dynamic list of riders.
    rider_id_counter (int): Last issued rider ID.
    running (bool): Main loop control flag.
    tick (int): Current simulated time.
    orders (list[Order]): Every order created in this session.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to its default values."""
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key (str): Name of the global variable.
        value (object): Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key (str): Name of the global variable.
        default (object): Returned when the key does not exist.

    Returns:
        object: The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
