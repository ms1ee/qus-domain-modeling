"""Shared constants for the food delivery dispatch simulator.

All distances are expressed in map units (0-800). The map is an 8x8 grid of
100x100 cells. Street lines lie on multiples of 100; cell centres (where
restaurants and customers are located) lie at ``100 * k + 50``.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_HALF = 50
LATTICE_STEP = 50

INITIAL_FUNDS = 5000
RIDER_RECRUIT_COST = 800
RIDER_SPEED = 10
MAX_RIDERS = 20
MAX_ORDERS_PER_RIDER = 2
ORDER_LOAD_PENALTY = 200
ORDER_REVENUE = 120

MAX_WAIT_TICKS = 3
ROAD_STEP_COST = 50
ACCESS_STEP_COST = 60

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SAVE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000
