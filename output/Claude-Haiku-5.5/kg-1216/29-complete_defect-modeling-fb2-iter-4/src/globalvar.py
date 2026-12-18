"""Process-wide global variable registry.

The registry holds shared runtime state (funds, riders, orders, simulated
time and so on) so that modules can exchange data without circular imports.
"""

_global_dict = {}


def _init():
    """Reset the registry and populate it with the default system keys.

    Keys created here:
        riders: list of Rider objects (initially empty).
        orders: list of Order objects (initially empty).
        funds: system fund balance (integer, may be negative).
        rider_id_counter: last issued rider id.
        running_state: True while the main loop should keep running.
        simulated_time: current tick number.
        order_counter: last issued order id.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running_state": True,
        "simulated_time": 0,
        "order_counter": 0,
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global registry.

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
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
