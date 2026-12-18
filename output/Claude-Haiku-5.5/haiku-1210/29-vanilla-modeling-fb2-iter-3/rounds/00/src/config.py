"""System-wide constants and default simulation parameters.

All distances are in map units (0-800), all times are in ticks.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8 x 8 grid

INITIAL_FUNDS = 1000
RECRUIT_COST = 300
RECRUIT_MIN_FUNDS = 300

RIDER_START_X = 435
RIDER_START_Y = 385
RIDER_SPEED = 10

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
