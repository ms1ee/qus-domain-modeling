"""Shared constants and tunable parameters for the dispatch simulator.

Other modules read these values as attributes of this module
(``import constants as C``), so values overridden by the optional
configuration file (see ``system.apply_config``) take effect everywhere.
"""

# Map geometry: 800x800 units, 8x8 cells of 100x100 units.
MAP_SIZE = 800
GRID_CELL = 100
GRID_COUNT = 8
COORD_MIN = 0
COORD_MAX = 800

# Funds and rider recruitment.
INITIAL_FUNDS = 300
HIRING_THRESHOLD = 300      # a rider is recruited whenever funds >= this value
HIRE_COST = 300             # funds consumed by each recruitment
MAX_RIDERS = 50
DELIVERY_FEE = 120          # income earned for each completed delivery
WAGE_PER_RIDER_TICK = 1     # running cost per rider per tick (can make funds negative)

# Rider behaviour.
RIDER_SPEED = 10            # units per tick
SPAWN_X = 50                # centre of the first grid cell
SPAWN_Y = 50
MAX_ORDERS_PER_RIDER = 2
LOAD_PENALTY = 100          # distance-equivalent penalty per queued order
MAX_WAIT_TICKS = 2          # ticks a rider yields to a blocking rider (deadlock avoidance)

# Rider states.
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

# Files.
CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"
