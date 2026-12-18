"""Global configuration constants for the food delivery dispatch simulator.

All tunable parameters live here so that they can be overridden from a
JSON configuration file (see ``system.load_config_file``).
"""

# ---------------------------------------------------------------------------
# Map and coordinate system
# ---------------------------------------------------------------------------
MAP_SIZE = 800                  # map is 800 x 800 units
CELL_SIZE = 100                 # each grid cell is 100 x 100 units
GRID_SIZE = 8                   # 8 x 8 grid of cells
NODE_STEP = 100                 # spacing of street intersections
CELL_CENTER_OFFSET = 50         # offset from a street to a cell centre

# ---------------------------------------------------------------------------
# Economy and fleet
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 5000
RIDER_COST = 500
MAX_RIDERS = 20
MAX_ORDERS_PER_RIDER = 3
ORDER_LOAD_PENALTY = 150        # distance-equivalent penalty per queued order
DELIVERY_FEE = 60
DEFAULT_RIDER_SPEED = 10        # units per tick
SPEED_CHOICES = (DEFAULT_RIDER_SPEED,)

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

# ---------------------------------------------------------------------------
# Simulation and interaction
# ---------------------------------------------------------------------------
MAX_TICKS_PER_COMMAND = 1000
HISTORY_LIMIT = 100
DEFAULT_SAVE_PATH = "data/state.json"
