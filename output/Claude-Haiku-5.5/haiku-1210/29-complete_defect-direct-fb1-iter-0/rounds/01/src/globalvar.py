"""Global variable store shared by all dispatch system modules.

Values live in a module-level dictionary so that every module can read and
write system-wide state (funds, riders, ID counters, running flag, simulated
time and configuration) without passing objects around explicitly.
"""

_global_dict = {}


def _init():
    """Reset the global variable store to its default values.

    Called on import and again whenever the system is (re)initialised.
    """
    _global_dict.clear()
    _global_dict.update({
        "riders": [],               # list[Rider]
        "rider_id_counter": 0,      # auto-increment source for rider IDs
        "funds": 0,                 # system funds (may be negative)
        "running": True,            # main loop control flag
        "tick": 0,                  # simulated time (one unit per tick)
        "order_counter": 0,         # auto-increment source for order IDs
        "orders": [],               # every order ever created (history)
        "pending_orders": [],       # orders waiting for a rider
        "config": {},               # system parameters loaded from JSON
        "grid": [[0] * 8 for _ in range(8)],  # rider occupancy per cell
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _global_dict.get(key, default)


def get_config(key, default=None):
    """Return a configuration parameter.

    Args:
        key: Configuration key, e.g. ``"rider_speed"``.
        default: Fallback when the key is not configured.

    Returns:
        The configured value or ``default``.
    """
    return (get_value("config") or {}).get(key, default)


def add_funds(amount):
    """Add ``amount`` (may be negative) to the system funds.

    Args:
        amount: Integer amount to add.

    Returns:
        The new fund balance.
    """
    new_value = int(get_value("funds", 0) or 0) + int(amount)
    set_value("funds", new_value)
    return new_value


_init()
