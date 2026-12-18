"""Configuration constants for the food delivery dispatch simulator.

All values are module-level constants. Edit this file to customise the
simulation parameters described in the PRD.
"""

# Map geometry
MAP_SIZE = 800                      # 800x800 coordinate system
CELL_SIZE = 100                     # each grid cell is 100x100 units
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8x8 cells
COORD_MIN = 0                       # accepted user input range
COORD_MAX = 1000

# Funds and recruitment
INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300        # funds must be >= this to recruit
RECRUIT_COST = 500                  # deducted per recruited rider

# Rider parameters
RIDER_START_X = 400
RIDER_START_Y = 400
RIDER_SPEED = 20                    # units per tick (PRD section 2.2)

# Rider states (PRD section 3.2)
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Simulation limits and persistence
MAX_TICKS_PER_ORDER = 10000
DEFAULT_STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"
