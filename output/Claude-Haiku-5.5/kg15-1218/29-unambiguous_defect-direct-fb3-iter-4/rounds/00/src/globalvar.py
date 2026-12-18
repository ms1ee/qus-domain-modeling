"""Global variable store shared across modules.

The store is a simple key/value registry. Keys used by the program:

* ``funds`` (int): system fund balance.
* ``riders`` (list[Rider]): rider pool.
* ``rider_id_counter`` (int): last issued rider id.
* ``running`` (bool): main loop control flag.
* ``tick`` (int): simulated time.
* ``orders`` (list[Order]): every order created in this session.
"""

import config as cfg

_global_dict = {}


def _init():
    """Reset the global store to its default values."""
    global _global_dict
    _global_dict = {
        "funds": cfg.INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Variable name.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Fetch a value from the global store.

    Args:
        key (str): Variable name.
        default: Value returned when the key is absent.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
