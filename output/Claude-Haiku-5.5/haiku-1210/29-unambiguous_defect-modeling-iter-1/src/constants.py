"""Project-wide constants for the food delivery dispatch simulator.

All distances are expressed in map units. The map is 800x800 units and is
divided into an 8x8 grid of 100x100 cells. Street intersections (and therefore
restaurant and customer locations) lie on multiples of 100.
"""

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
NODE_STEP = CELL_SIZE

# Economy and capacity
INITIAL_FUNDS = 1000
RIDER_RECRUITMENT_COST = 200
DELIVERY_REWARD = 30
MAX_RIDERS = 20
MIN_RIDERS = 2
MAX_ORDERS_PER_RIDER = 3
ORDER_LOAD_PENALTY = 150

# Rider movement
MIN_RIDER_SPEED = 10
MAX_RIDER_SPEED = 20
MAX_BLOCKED_TICKS = 3

# Rider states
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Order statuses
ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

# Command-line limits
MAX_TICKS_PER_COMMAND = 1000
DEFAULT_STATE_FILE = "dispatch_state.json"
