"""Global variable store used across the simulator.

Keys used by the program:
    "funds"             int, system funds (may be negative)
    "rider_id_counter"  int, last issued rider ID
    "running_state"     bool, main loop control flag
    "current_tick"      int, simulated time
    "riders"            list[Rider], dynamic rider list
"""

from constants import INITIAL_FUNDS

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Creates a fresh rider list, sets the initial funds, the rider ID counter
    to 0, the running state to True and the tick counter to 0.
    """
    global _global_dict
    _global_dict = {
        "funds": INITIAL_FUNDS,
        "rider_id_counter": 0,
        "running_state": True,
        "current_tick": 0,
        "riders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: The global variable name.
        value: The value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: The global variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
