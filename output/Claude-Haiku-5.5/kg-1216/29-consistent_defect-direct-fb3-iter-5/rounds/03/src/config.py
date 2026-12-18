"""System-wide constants for the food delivery dispatch simulator.

All numeric parameters used across modules are defined here so that they can
be adjusted in one place.
"""

# Map geometry ---------------------------------------------------------------
MAP_SIZE = 800                 # Map is 800x800 units
GRID_CELL_SIZE = 100           # Each grid cell is 100x100 units
GRID_CELLS = 8                 # 8x8 cells (64 total)
DISPLAY_STEP = 50              # ASCII map resolution: one character per 50 units

# Coordinate validation ------------------------------------------------------
COORD_MIN = 0
COORD_MAX = MAP_SIZE           # Valid coordinates are integers in [0, 800]

# Funds and recruitment ------------------------------------------------------
START_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500

# Rider parameters -----------------------------------------------------------
RIDER_START_X = 400
RIDER_START_Y = 400
RIDER_SPEED = 10               # Initial rider speed in units per tick (PRD 2.1)

# Rider states ---------------------------------------------------------------
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Order statuses -------------------------------------------------------------
ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

# Command line ---------------------------------------------------------------
MAX_TICKS_PER_COMMAND = 1000

# Files ----------------------------------------------------------------------
LOG_FILE = "dispatch.log"
STATE_FILE = "simulation_state.json"
