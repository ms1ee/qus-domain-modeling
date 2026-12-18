"""Configuration constants for the food delivery dispatch simulator.

All tunable system parameters live here so they can be adjusted in one place.
"""

# Map geometry: an 8x8 grid of 100x100 cells covering an 800x800 area.
GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE  # 800

# Economy and fleet parameters.
INITIAL_FUNDS = 1000
RIDER_COST = 200
MAX_RIDERS = 20
MAX_ORDERS_PER_RIDER = 3
NEARBY_THRESHOLD = 300      # Max distance (units) to consider an existing rider "nearby".
LOAD_PENALTY = 150          # Assignment score penalty per already-assigned order.

# Rider initial attributes and movement parameters.
DEFAULT_RIDER_SPEED = 10        # Units moved per tick (reasonable, fixed value).
# Initial location of a new rider: the grid cell center for cell (4, 4),
# computed as (grid // 100) * 100 + 50 per axis. Per the PRD, any point that
# is not an integer-hundred location is a road.
SPAWN_POINT = ((400 // CELL_SIZE) * CELL_SIZE + 50,
               (400 // CELL_SIZE) * CELL_SIZE + 50)
MAX_WAIT_TICKS = 3              # Ticks a rider waits for a blocking idle rider before proceeding.

# Interaction parameters.
MAX_TICKS_PER_COMMAND = 1000
HISTORY_LIMIT = 100
DEFAULT_STATE_FILE = "dispatch_state.json"
