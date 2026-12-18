"""Process-wide shared state storage.

Values are kept in a single module-level dictionary.  Use ``set_value`` and
``get_value`` to access them.  The key ``"riders"`` holds the list of
``Rider`` objects.
"""

import config

_global_dict = {}


def _init():
    """Initialise (or reset) all global variables to their default values.

    Keys created:
        riders: empty list of Rider objects.
        funds: initial system funds.
        rider_id_counter: counter used to generate unique rider IDs.
        order_counter: counter used to generate unique order IDs.
        orders: list of every Order created in this session.
        system_running: main-loop control flag.
        current_tick: simulated time, incremented once per tick.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": config.INITIAL_FUNDS,
        "rider_id_counter": 0,
        "order_counter": 0,
        "orders": [],
        "system_running": True,
        "current_tick": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
