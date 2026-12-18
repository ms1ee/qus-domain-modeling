"""Global variable store shared across the dispatch system.

The store is a simple module-level dictionary. Keys used by the system:

* ``funds`` (int): system fund balance, may be negative.
* ``riders`` (list[Rider]): dynamic list of riders.
* ``rider_id_counter`` (int): last issued rider ID.
* ``running`` (bool): main loop control flag.
* ``time`` (int): simulated tick counter.
* ``orders`` (list[Order]): order history.
* ``config`` (dict): system parameters.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to its default values.

    Returns:
        None
    """
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "config": {},
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Variable name.
        value: Value to store.

    Returns:
        None
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Retrieve a value from the global store.

    Args:
        key (str): Variable name.
        default: Value returned when the key is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
