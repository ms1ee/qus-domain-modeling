"""Global variable store shared by the food delivery dispatch simulator.

System-wide state (funds, riders, the simulation clock, configuration and the
order history) is kept in a module-level dictionary so that every module can
read and update it without passing objects around explicitly.
"""

DEFAULT_CONFIG = {
    "initial_funds": 3000,
    "recruit_cost": 500,
    "max_riders": 10,
    "delivery_fee": 50,
}

_global_dict = {}


def _init():
    """Initialise the global variable store with default values.

    Calling this function again resets every stored value to its default.
    Default values:
        config:           copy of DEFAULT_CONFIG (system parameters)
        funds:            initial system funds
        riders:           empty rider list
        rider_id_counter: 0 (last issued rider id)
        running:          True (main loop keeps running)
        time:             0 (simulated tick counter)
        orders:           empty order history
    """
    global _global_dict
    _global_dict = {
        "config": dict(DEFAULT_CONFIG),
        "funds": DEFAULT_CONFIG["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global variable store.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
