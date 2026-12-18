"""Shared configuration constants for the food delivery dispatch simulator.

All tunable parameters live here so that other modules can import them
without depending on each other.
"""

# Map geometry -------------------------------------------------------------
MAP_SIZE = 800                      # 800 x 800 coordinate system
CELL_SIZE = 100                     # each grid cell is 100 x 100 units
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 cells (9 x 9 intersections)

# Input validation bounds (user-entered coordinates) -----------------------
INPUT_MIN = 0
INPUT_MAX = 1000

# Economy ------------------------------------------------------------------
INITIAL_FUNDS = 1000
RECRUIT_COST = 500
RECRUIT_MIN_FUNDS = 300

# Rider parameters ---------------------------------------------------------
RIDER_START_X = 400
RIDER_START_Y = 400
RIDER_SPEED = 10                    # units per tick (initial attribute of recruited riders)
MAX_WAIT_TICKS = 2                  # conflict-avoidance wait before forcing a move

# Simulation ---------------------------------------------------------------
MAX_SIMULATION_TICKS = 5000         # safety bound for the `start` command
DEFAULT_STATE_FILE = "dispatch_state.json"

# Rider state enumeration --------------------------------------------------
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
