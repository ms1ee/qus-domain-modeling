"""Process-wide global variable store for the dispatch simulator.

Keys used across the program:
    funds              -- system funds (int, may go negative)
    riders             -- list of Rider objects
    rider_id_counter   -- last issued rider ID (int)
    running            -- main loop control flag (bool)
    time               -- current simulation tick (int)
    orders             -- list of all Order objects (history)
    pending_orders     -- list of Order objects not yet assigned
    initial_funds      -- starting funds (int, configurable)
    recruit_min_funds  -- minimum funds required to recruit (int)
    recruit_cost       -- cost per recruited rider (int)
    rider_speed        -- initial movement speed of new riders (int, units/tick)
"""

_store = {}


def _init():
    """Reset every global variable to its default value.

    Lists are re-created on each call so no state leaks between resets.
    """
    _store.clear()
    _store.update({
        "funds": 1000,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
        "initial_funds": 1000,
        "recruit_min_funds": 300,
        "recruit_cost": 500,
        "rider_speed": 10,
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any value to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
