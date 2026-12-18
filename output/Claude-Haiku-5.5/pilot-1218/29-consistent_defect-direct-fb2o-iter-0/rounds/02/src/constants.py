"""Shared constants for the food delivery dispatch simulator."""

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
COORD_MIN = 0
COORD_MAX = 1000  # bound used for user input validation
DISPLAY_CELL = 50  # units represented by one ASCII character
MAP_CHARS = 16  # ASCII map is MAP_CHARS x MAP_CHARS

# Funds and recruitment
INITIAL_FUNDS = 1000
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 500

# Rider parameters
# Riders start on a road (a non-hundreds point), at the cell centre (450, 450)
# so they do not coincide with a restaurant/customer location.
RIDER_START_X = 450
RIDER_START_Y = 450
RIDER_SPEED = 20  # units per tick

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
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

# Files
DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"
