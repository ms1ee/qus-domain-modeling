"""Process-wide global variable store.

Values are kept in a module-level dictionary. Call ``_init()`` to reset all
variables to their startup defaults. The key ``"riders"`` holds a
``list[Rider]``.
"""

import config

_global_dict = {}


def _init():
    """Reset all global variables to their startup defaults.

    Defaults:
        funds: system funds (START_FUNDS).
        riders: empty rider list.
        rider_id_counter: 0, used to generate unique rider IDs.
        order_counter: 0, used to generate unique order IDs.
        orders: empty order history list.
        running: True, controls the main loop.
        tick: 0, simulated time.
    """
    global _global_dict
    _global_dict = {
        "funds": config.START_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "order_counter": 0,
        "orders": [],
        "running": True,
        "tick": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Variable name.
        value: Any value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Variable name.
        default: Value returned when ``key`` is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


_init()
