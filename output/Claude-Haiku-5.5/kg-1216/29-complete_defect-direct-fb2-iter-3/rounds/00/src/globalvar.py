"""Global variable store shared by all dispatch system modules.

The store is a simple module-level dictionary. Call ``_init()`` to reset every
value to its default. ``set_value`` and ``get_value`` read and write entries
by key. The key ``"riders"`` holds ``list[Rider]``.
"""

import copy

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_speed": 25,
    "max_wait_ticks": 3,
    "load_penalty": 150,
    "max_riders": 12,
}

_global_values = {}


def _init():
    """Reset all global values to their startup defaults.

    Keys initialised:
        riders: empty rider list.
        rider_id_counter: 0, last rider ID issued.
        funds: 0, system funds (may be negative).
        running: True, controls the main loop.
        tick: 0, simulated time.
        orders: empty list of Order objects.
        config: copy of DEFAULT_CONFIG.
    """
    _global_values.clear()
    _global_values.update({
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "config": copy.deepcopy(DEFAULT_CONFIG),
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global value.
        value: Any Python object.
    """
    _global_values[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global value.
        default: Returned when the key is missing.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_values.get(key, default)


_init()
