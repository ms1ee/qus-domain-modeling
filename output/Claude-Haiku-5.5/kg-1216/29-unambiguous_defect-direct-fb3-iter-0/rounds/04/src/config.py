"""Global configuration constants for the food delivery dispatch simulator.

All tunable parameters live here so they can be adjusted in one place.
"""

# Map geometry: an 800x800 coordinate system split into an 8x8 grid of
# 100x100 cells. Streets run along the lines x % 100 == 0 or y % 100 == 0.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
NODE_STEP = CELL_SIZE  # distance between adjacent street intersections
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Economics
INITIAL_FUNDS = 10000
RECRUIT_COST = 500
DELIVERY_FEE = 120

# Rider limits and behaviour
MAX_RIDERS = 20
MAX_ORDERS_PER_RIDER = 3
DEFAULT_SPEED = 10  # units per tick
DEFAULT_SPAWN = (100, 50)  # road point on the x=100 street, between intersections
LOAD_PENALTY = 300  # distance-equivalent penalty per already-assigned order

# Persistence
DEFAULT_STATE_FILE = "dispatch_state.json"
