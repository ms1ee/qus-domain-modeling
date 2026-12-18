"""System-wide constants for the food delivery dispatch simulator.

Values defined here can be overridden at start-up through the JSON
configuration file handled by ``system.load_config``. Only upper-case
names defined in this module are considered configurable.
"""

# Map geometry (800x800 units, 8x8 grid of 100x100 cells).
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
STREET_STEP = CELL_SIZE  # Streets lie on lines whose coordinate is a multiple of this value.

# Funds and rider recruitment.
INITIAL_FUNDS = 300
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 300
ORDER_FEE = 150
FUEL_DIVISOR = 10  # Fuel cost of a delivery is distance // FUEL_DIVISOR.

# Rider behaviour.
DEFAULT_SPEED = 10       # Units travelled per tick.
SPAWN_POINT = (400, 400)  # Initial position of newly recruited riders (map centre, a street intersection).
WAIT_LIMIT = 3           # Ticks a rider yields to another rider before forcing progress.

# Assignment.
LOAD_PENALTY = 150       # Distance-equivalent penalty per already assigned order.

# Persistence, logging and input history.
MAX_HISTORY = 100
DATA_FILE = "dispatch_data.json"
CONFIG_FILE = "dispatch_config.json"
LOG_FILE = "dispatch.log"
