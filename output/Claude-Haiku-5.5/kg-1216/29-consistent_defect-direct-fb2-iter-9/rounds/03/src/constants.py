"""Shared constants for the food delivery dispatch simulator.

All numeric parameters live here so they can be overridden at start-up via
the JSON configuration file (see ``persistence.load_config``).
"""

# Map geometry ---------------------------------------------------------------
MAP_SIZE = 800                      # 800 x 800 coordinate system
CELL_SIZE = 100                     # each grid cell is 100 x 100 units
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 cells (64 total)

# ASCII display --------------------------------------------------------------
DISPLAY_SIZE = 16                   # 16 x 16 character map
DISPLAY_UNIT = 50                   # one character represents 50 units

# Input validation -----------------------------------------------------------
INPUT_MIN = 0
INPUT_MAX = 1000

# Funds and recruitment ------------------------------------------------------
INITIAL_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500

# Rider parameters -----------------------------------------------------------
# Spawn point: the (400, 400) location from PRD 2.1, converted to its grid
# cell center with center = (x // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2.
RIDER_SPAWN_X = 450
RIDER_SPAWN_Y = 450
RIDER_SPEED = 10                    # units per tick (initial rider attribute, PRD 2.1)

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
ORDER_PENDING = "pending"          # created, not yet assigned to a rider
ORDER_ASSIGNED = "assigned"        # appended to a rider, not yet acknowledged
ORDER_ACCEPTED = "accepted"        # acknowledged by the rider (accepted_order)
ORDER_PICKING_UP = "picking_up"    # rider is travelling to the restaurant
ORDER_DELIVERING = "delivering"    # food collected, travelling to customer
ORDER_COMPLETED = "completed"      # delivered to the customer

# Persistence ----------------------------------------------------------------
DEFAULT_STATE_FILE = "dispatch_state.json"
