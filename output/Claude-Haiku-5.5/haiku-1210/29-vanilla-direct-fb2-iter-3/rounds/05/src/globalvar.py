"""Global variable storage shared across the dispatch simulator.

The module keeps a single dictionary of runtime values. Call ``_init()``
once at start-up to reset every value to its default. Other modules read
and write values through ``get_value`` and ``set_value``.

Keys used by the program:
    params          dict of tunable system parameters
    funds           system funds (int, may become negative)
    riders          list of Rider objects
    rider_id_counter  last rider id handed out (int)
    running         main loop running flag (bool)
    tick            current simulated time (int)
    orders          list of all Order objects ever created
"""

DEFAULT_PARAMS = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_speed": 10,
    "initial_x": 435,
    "initial_y": 385,
}

_global_dict = {}


def _init():
    """Reset the global dictionary to its default start-up values."""
    global _global_dict
    _global_dict = {
        "params": dict(DEFAULT_PARAMS),
        "funds": DEFAULT_PARAMS["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global value.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global value.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
