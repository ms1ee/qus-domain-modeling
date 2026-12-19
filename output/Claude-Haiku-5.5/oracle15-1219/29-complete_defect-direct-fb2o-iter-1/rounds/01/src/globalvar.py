"""Global variable store shared by the dispatch system.

Keys used by the program:
    riders            list[Rider]      active riders
    rider_id_counter  int              last issued rider ID
    running           bool             main loop control flag
    tick              int              simulated clock (one unit per tick)
    funds             int              system fund balance (may be negative)
    orders            list[Order]      all orders created in this session
    config            dict             system parameters
    system            SystemManager    the active system manager
"""

_global_dict = {}


def _init():
    """Reset the global store and populate default values."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "funds": 0,
        "orders": [],
        "config": {},
        "system": None,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if absent.
    """
    return _global_dict.get(key, default)


_init()
