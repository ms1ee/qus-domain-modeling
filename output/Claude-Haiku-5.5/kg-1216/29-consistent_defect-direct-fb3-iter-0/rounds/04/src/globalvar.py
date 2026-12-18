"""Process-wide key/value store shared by all system modules.

The store is a simple dictionary.  Well-known keys:

* ``funds``            -- system fund balance (int, may be negative)
* ``riders``           -- list of ``rider.Rider`` objects
* ``rider_id_counter`` -- last issued rider ID
* ``running``          -- main loop control flag (bool)
* ``tick``             -- current simulated time (int)
* ``pending_orders``   -- orders waiting for a rider
* ``orders``           -- full order history (list of ``order_model.Order``)
* ``params``           -- configurable system parameters (dict)
"""

import copy

# Default parameters.  Per PRD 2.1, newly recruited riders start at
# location (400, 400) with speed 10 units/tick and status 0 (idle).
_DEFAULT_PARAMS = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "rider_start_x": 400,
    "rider_start_y": 400,
}

_store = {}


def get_default_params():
    """Return a fresh deep copy of the default system parameters.

    Returns:
        dict: Default parameter mapping.
    """
    return copy.deepcopy(_DEFAULT_PARAMS)


def _init():
    """Reset the global store to its default values.

    Any previously stored values are discarded.
    """
    _store.clear()
    params = get_default_params()
    _store.update({
        "funds": params["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "pending_orders": [],
        "orders": [],
        "params": params,
    })


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key (str): Global variable name.
        value: Any Python object.
    """
    _store[key] = value


def get_value(key):
    """Return the value stored under ``key``.

    Args:
        key (str): Global variable name.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _store.get(key)


_init()
