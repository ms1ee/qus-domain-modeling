"""Project-wide constants for the food delivery dispatch simulator."""

# Map geometry
MAP_SIZE = 800                 # 800x800 coordinate system
CELL_SIZE = 100                # each grid cell is 100x100 units
GRID_CELLS = 8                 # 8x8 grid (64 cells)
LATTICE_STEP = 50              # path planning / rendering resolution

# Economy and recruitment
INITIAL_FUNDS = 1000
RECRUIT_THRESHOLD = 300        # funds required before recruiting
RECRUIT_COST = 300             # cost deducted per recruited rider

# Rider defaults
RIDER_START_X = 435
RIDER_START_Y = 385
RIDER_SPEED = 10               # units per tick

# Rider states
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Input limits
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Persistence
DEFAULT_STATE_FILE = "dispatch_state.json"
STATE_FILE_VERSION = 1
