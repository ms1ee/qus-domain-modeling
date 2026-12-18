"""Shared constants for the food delivery dispatch simulator.

All distances are expressed in map units (0-800). The map is an 8x8 grid of
100x100 cells. Streets lie on the grid lines (coordinates that are multiples
of 100), and restaurant/customer locations sit at cell centers
(coordinates of the form 100k + 50).
"""

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
LATTICE_STEP = 50
LATTICE_MAX = MAP_SIZE // LATTICE_STEP  # 16 lattice steps per axis

# Economy and fleet parameters (overridable through a JSON config file)
INITIAL_FUNDS = 10000
RECRUIT_COST = 500
MAX_RIDERS = 20
DEFAULT_SPEED = 100          # map units per tick
DELIVERY_FEE = 60
LOAD_PENALTY = 200           # distance penalty per already assigned order

DEFAULT_SETTINGS = {
    "initial_funds": INITIAL_FUNDS,
    "recruit_cost": RECRUIT_COST,
    "max_riders": MAX_RIDERS,
    "default_speed": DEFAULT_SPEED,
    "delivery_fee": DELIVERY_FEE,
    "load_penalty": LOAD_PENALTY,
}

DEFAULT_STATE_FILE = "dispatch_state.json"
DEFAULT_CONFIG_FILE = "config.json"

# Rider state enumeration
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Street intersections where riders are initially placed (all on roads).
SPAWN_POINTS = [
    (0, 0), (800, 800), (400, 0), (0, 400), (800, 400),
    (400, 800), (200, 200), (600, 600), (200, 600), (600, 200),
    (0, 800), (800, 0), (400, 400), (100, 300), (700, 100),
    (300, 700), (500, 300), (300, 100), (100, 500), (700, 500),
]
