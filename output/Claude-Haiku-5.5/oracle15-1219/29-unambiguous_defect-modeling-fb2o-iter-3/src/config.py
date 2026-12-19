"""Central configuration constants for the food delivery dispatch simulator.

All values are module-level constants. Selected values can be overridden at
start-up from a JSON settings file (see ``persistence.load_settings``).
"""

# Map geometry: an 800x800 unit area split into an 8x8 grid of 100x100 cells.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

# Economy parameters.
INITIAL_FUNDS = 5000
RECRUITMENT_COST = 500
DELIVERY_FEE = 200

# Rider parameters. Speed is in map units per tick; 10 units/tick is a
# reasonable pace (one 100-unit block every 10 ticks).
MAX_RIDERS = 20
MAX_ORDERS_PER_RIDER = 3
BASE_SPEED = 10
SPEED_STEP = 0

# Assignment scoring: distance-equivalent penalty per already queued order.
LOAD_PENALTY = 150

# Command-line behaviour.
MAX_HISTORY = 200
MAX_TICKS_PER_TICK_COMMAND = 1000
MAX_RUN_TICKS = 10000

# File locations (relative to the working directory).
DEFAULT_SETTINGS_FILE = "settings.json"
DEFAULT_STATE_FILE = "state.json"
