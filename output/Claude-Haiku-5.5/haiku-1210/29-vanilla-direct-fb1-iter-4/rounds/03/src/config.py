"""Global constants and tunable parameters for the food delivery dispatch simulator.

All coordinates are in units on an 800x800 map divided into an 8x8 grid of
100x100 cells. Points at multiples of 100 lie on streets; cell centres
(e.g. 50, 150, ...) are restaurant and customer locations.
"""

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Funds and recruitment
INITIAL_FUNDS = 1000
RECRUIT_COST = 300
RECRUIT_MIN_FUNDS = 300

# Rider defaults
RIDER_SPEED = 10
RIDER_START_X = 435
RIDER_START_Y = 385

# Rider states
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Files
SAVE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"
