"""Global variable store and system-wide constants.

This module holds the shared mutable state of the dispatch simulator
(funds, rider list, rider ID counter, tick counter, running flag, ...).
Other modules read and write this state through ``get_value`` and
``set_value`` so that no module needs to own the global state directly.
"""

# ---------------------------------------------------------------------------
# Map parameters
# ---------------------------------------------------------------------------
GRID_SIZE = 8                      # 8 x 8 cells
CELL_SIZE = 100                    # each cell is 100 x 100 units
MAP_SIZE = GRID_SIZE * CELL_SIZE   # 800 x 800 units

# ---------------------------------------------------------------------------
# Economic and capacity parameters
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 2000       # starting system funds
RECRUIT_COST = 300         # cost deducted when a rider is recruited
DELIVERY_FEE = 80          # income credited for each delivered order
MAX_RIDERS = 12            # upper bound on concurrently employed riders
MAX_LOAD = 3               # maximum number of orders held by one rider
MIN_SPEED = 40             # rider speed range (units per tick)
MAX_SPEED = 60

# ---------------------------------------------------------------------------
# Rider states
# ---------------------------------------------------------------------------
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_global_dict = {}


def _init():
    """Reset every global variable to its initial value.

    Called by ``system.init_system`` at startup. Creates an empty rider list,
    a zero rider ID counter, the initial funds, and a running flag set to True.
    """
    global _global_dict
    _global_dict = {
        "funds": INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "pending_orders": [],
        "orders": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key (str): Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the global variable stored under ``key``.

    Args:
        key (str): Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
