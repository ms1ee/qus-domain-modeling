"""System-wide configuration constants for the food delivery dispatch simulator."""

# Map geometry: an 800x800 coordinate system split into an 8x8 grid of 100x100 cells.
MAP_SIZE = 800
GRID_CELL = 100
GRID_DIM = 8

# Economic parameters.
INITIAL_FUNDS = 10000
RIDER_RECRUIT_COST = 500
DELIVERY_FEE = 80

# Rider limits and movement parameters.
MAX_RIDERS = 20
# Riders move at a fixed, reasonable pace of 10 units per tick.
RIDER_SPEED_MIN = 10
RIDER_SPEED_MAX = 10
MAX_BLOCK_WAIT = 3

# Assignment load-balancing weight: each active order adds this penalty.
LOAD_PENALTY = 150

# Command-line limits and persistence.
MAX_TICKS_PER_COMMAND = 1000
STATE_FILE = "dispatch_state.json"
LOG_LEVEL = "WARNING"
