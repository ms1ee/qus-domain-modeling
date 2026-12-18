"""Process-wide global variable store.

Values are kept in a module-level dictionary. The store must be initialised
through :func:`_init` (normally done by :func:`system.init_system`); accessors
fall back to supplied defaults when a key is missing.
"""

import config

_global_dict = {}


def _init():
    """(Re)initialise the global variable store with default values.

    Default values:
        riders: empty list of Rider objects.
        orders: empty order history list.
        rider_id_counter: 0.
        running: True.
        tick: 0 (simulated time).
        funds: config.INITIAL_FUNDS.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "riders": [],
            "orders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "funds": config.INITIAL_FUNDS,
        }
    )


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Variable name.
        value: Any Python object.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key (str): Variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


def get_list(key):
    """Return the list stored under ``key``, creating an empty list if absent.

    Args:
        key (str): Variable name.

    Returns:
        list: The stored list object (mutations are persisted).
    """
    value = _global_dict.get(key)
    if value is None:
        value = []
        _global_dict[key] = value
    return value
