"""Global variable store shared by the simulator modules.

The store is a simple dictionary wrapped by ``set_value`` and ``get_value``.
Well-known keys used across the program:

* ``funds``           -- system funds (int, may be negative)
* ``riders``          -- list of Rider objects
* ``rider_id_counter``-- last issued rider ID
* ``running``         -- main loop control flag (bool)
* ``time``            -- current simulation tick (int)
* ``orders``          -- every Order created so far
* ``pending_orders``  -- orders waiting for a rider
* ``config``          -- system parameters (dict)
* ``grid_map``        -- 8x8 list of cell centre coordinates
"""

_global_dict = {}


def _init():
    """Reset the global store to its default values."""
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
        "config": None,
        "grid_map": None,
    }


def set_value(key, value):
    """Store ``value`` under ``key``."""
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key`` or ``default`` if absent."""
    return _global_dict.get(key, default)


_init()
