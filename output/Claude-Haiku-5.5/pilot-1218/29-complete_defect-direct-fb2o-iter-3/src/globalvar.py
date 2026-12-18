"""Global variable store shared by the dispatch simulator modules.

The store is a simple module-level dictionary. ``_init`` resets it to the
default values used by the simulator. ``set_value`` and ``get_value`` provide
keyed access, for example the rider list is stored under the key ``"riders"``.
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values.

    Default values:
        riders: empty list of Rider objects.
        rider_id_counter: 0 (used to generate unique rider IDs).
        system_running: True (controls the main loop).
        funds: 0 (system funds, may be negative).
        tick: 0 (current simulated time unit).
        orders: empty list of Order objects.
        completed_orders: empty list of completed Order objects.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "system_running": True,
        "funds": 0,
        "tick": 0,
        "orders": [],
        "completed_orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Hashable identifier, e.g. ``"riders"``.
        value: Any value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier used with :func:`set_value`.
        default: Value returned when ``key`` is missing.

    Returns:
        The stored value, or ``default`` when the key does not exist.
    """
    return _global_dict.get(key, default)
