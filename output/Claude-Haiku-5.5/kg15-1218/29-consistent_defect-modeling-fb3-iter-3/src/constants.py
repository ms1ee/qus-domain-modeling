"""Shared constants for the food delivery dispatch simulator.

All units are coordinate units unless stated otherwise. The map is 800x800
units, divided into 8x8 cells of 100x100 units each.
"""

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8

# Display geometry (16x16 ASCII map, one character every 50 units)
DISPLAY_CELLS = 16
DISPLAY_STEP = 50

# Economy and recruitment
INITIAL_FUNDS = 1000
RECRUIT_COST = 500
RECRUIT_MIN_FUNDS = 300

# Rider parameters
RIDER_SPEED = 20
# Initial rider location: the PRD start point (400, 400) converted to its
# grid cell centre using center = (grid // 100) * 100 + 50 (PRD 3.4).
RIDER_START_X = 450
RIDER_START_Y = 450

# User input validation range
INPUT_MIN = 0
INPUT_MAX = 1000

# Persistence paths
CONFIG_PATH = "dispatch_config.json"
DATA_PATH = "dispatch_state.json"
LOG_PATH = "dispatch.log"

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
