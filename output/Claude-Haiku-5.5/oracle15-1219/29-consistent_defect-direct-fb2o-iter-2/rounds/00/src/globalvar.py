"""Global variable store shared by the simulator modules.

Values live in a process-wide dictionary. ``_init()`` (re)creates the default
system state and ``set_value`` / ``get_value`` read and write entries. The key
``"riders"`` holds the ``list[Rider]`` of the running system.
"""

from settings import INITIAL_FUNDS

_global_dict = {}


def _init():
    """Reset the store to the default system state.

    Sets system funds, an empty rider list, the rider ID counter, the order
    list and ID counter, the running flag and the simulated time.
    """
    global _global_dict
    _global_dict = {
        "funds": INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "orders": [],
        "running": True,
        "time": 0,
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
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
