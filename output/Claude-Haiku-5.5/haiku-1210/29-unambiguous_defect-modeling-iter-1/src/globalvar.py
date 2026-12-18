"""Global variable store shared by all simulator modules.

The store is a simple module-level dictionary. Keys used by the system are:

* ``"riders"``: list of Rider objects
* ``"orders"``: list of Order objects (history)
* ``"funds"``: integer system funds
* ``"rider_id_counter"``: last issued rider id
* ``"is_running"``: boolean main-loop flag
* ``"simulated_time"``: integer tick counter
* ``"rider_recruitment_cost"``: integer cost per recruited rider
* ``"grid"``, ``"path_planner"``: map and pathfinding services
"""

_global_dict = {}


def _init():
    """Reset the global variable store to an empty dictionary."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the variable.
        value: Any value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier of the variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
