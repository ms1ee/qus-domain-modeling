"""Process-wide global variable store.

Values are kept in a module-level dictionary so that every module can share
system-level data (funds, riders, tick counter, configuration) without
circular imports. Call ``_init()`` once at startup to reset the store.
"""

_global_dict = {}


def _init():
    """Reset the global store and populate the default system variables.

    Default keys:
        riders: list of Rider objects (initially empty).
        rider_id_counter: last issued rider ID (starts at 0).
        funds: system fund balance (integer, may be negative).
        running: main-loop control flag (True).
        tick: simulated time counter (0).
        orders: list of every Order created so far.
        order_counter: last issued order ID (starts at 0).
        config: system parameter dictionary (filled by system.init_system).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_counter": 0,
        "config": {},
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
