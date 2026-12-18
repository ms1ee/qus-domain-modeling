"""Shared constants and default configuration for the dispatch simulator.

All distances are expressed in map units. The map spans 0..800 on both axes
and is divided into an 8x8 grid of 100x100 cells.
"""

MAP_SIZE = 800            # the map is 800 x 800 units
CELL_SIZE = 100           # each grid cell is 100 x 100 units
GRID_DIM = 8              # 8 x 8 cells (64 in total)
LATTICE_STEP = 50         # route-planning resolution: one step is 50 units
RIDER_SPEEDS = (10, 20)   # speeds cycled through for new riders (units/tick)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_CONFIG = {
    "initial_funds": 1000,        # starting system funds
    "recruit_cost": 150,          # cost deducted for each recruited rider
    "max_riders": 12,             # upper bound on the rider roster
    "max_orders_per_rider": 3,    # maximum queued orders for one rider
    "load_penalty": 150,          # distance penalty per already-queued order
    "delivery_fee": 60,           # revenue credited on each completed order
}

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_SNAPSHOT_PATH = "snapshot.json"
MAX_TICKS_PER_COMMAND = 10000
