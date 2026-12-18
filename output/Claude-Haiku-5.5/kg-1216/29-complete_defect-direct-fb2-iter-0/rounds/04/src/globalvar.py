"""Process-wide global variable store for the dispatch simulator.

Keys used across the program:
    riders            list[Rider]      active rider list (dynamic, CRUD)
    rider_id_counter  int              auto-incrementing rider ID source
    funds             int              system fund balance (may be negative)
    running           bool             main loop control flag
    tick              int              simulated time (units of one tick)
    orders            list[Order]      every order created in this session
    params            dict             tunable system parameters
"""

DEFAULT_PARAMS = {
    "map_size": 800,
    "grid_cell": 100,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_revenue": 100,
    "fuel_divisor": 10,
    "rider_speed": 10,
    "load_penalty": 150,
    "max_stall_ticks": 3,
}

_global_dict = {}


def _init():
    """Reset the global store to its initial state.

    Rider list is empty, rider ID counter is 0, funds are 0, the system is
    running, the simulated tick is 0 and default parameters are loaded.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "params": dict(DEFAULT_PARAMS),
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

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


def get_param(name):
    """Return a system parameter by name.

    Args:
        name: Parameter name, one of ``DEFAULT_PARAMS``.

    Returns:
        The current parameter value.
    """
    params = _global_dict.get("params", DEFAULT_PARAMS)
    return params.get(name, DEFAULT_PARAMS[name])


_init()
