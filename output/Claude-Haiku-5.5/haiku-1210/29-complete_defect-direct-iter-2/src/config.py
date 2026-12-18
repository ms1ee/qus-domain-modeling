"""System-wide configuration constants for the food delivery dispatch simulator.

Every value in this module can be overridden at start-up by a JSON
configuration file (see ``persistence.load_config``). Only upper-case
attributes that already exist in this module can be overridden.
"""

# Map geometry: an 8x8 grid of 100x100 cells covering an 800x800 area.
GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
CELL_CENTER_OFFSET = CELL_SIZE // 2

# Economy and recruitment.
INITIAL_FUNDS = 300
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 300
DELIVERY_FEE = 100

# Rider parameters.
DEFAULT_RIDER_SPEED = 50          # units per tick
RIDER_START_POSITION = (50, 50)   # centre of cell (0, 0)
LOAD_PENALTY = 200                # extra score per already-queued order

# Simulation limits.
MAX_TICKS_PER_ORDER = 10000
MAX_MANUAL_TICKS = 1000

# Files.
DATA_FILE = "dispatch_state.json"
CONFIG_FILE = "dispatch_config.json"
LOG_FILE = "dispatch.log"
HISTORY_FILE = ".dispatch_history"
