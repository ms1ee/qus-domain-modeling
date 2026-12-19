"""Static configuration constants and default system parameters.

The values in this module describe the 800x800 map, the rider state enum,
human-readable state names and the default runtime parameters. Runtime
parameters can be overridden through a JSON configuration file (see
``persistence.load_config``).
"""

# Map geometry (units). The map is an 8x8 grid of 100x100 cells, so the
# road network has 9x9 intersections at integer hundreds.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8
MIN_COORD = 0
MAX_COORD = MAP_SIZE

# Rider state enumeration.
RIDER_STATE_IDLE = 0
RIDER_STATE_PICKING_UP = 1
RIDER_STATE_DELIVERING = 2

STATE_NAMES = {
    RIDER_STATE_IDLE: "idle",
    RIDER_STATE_PICKING_UP: "picking up",
    RIDER_STATE_DELIVERING: "delivering",
}

# Default runtime parameters.
DEFAULT_PARAMS = {
    "initial_funds": 1000,       # starting system funds
    "recruit_cost": 200,         # cost deducted when a rider is recruited
    "max_riders": 10,            # upper bound on simultaneous riders
    "order_fee": 50,             # income per delivered order
    "rider_upkeep": 1,           # cost per busy rider per tick
    "load_penalty": 5,           # extra ticks counted per queued order
    "rider_speeds": [10],        # reasonable rider speed (units/tick)
    "default_rider_speed": 10,   # speed used when none is specified
}
