"""Shared configuration constants for the food delivery dispatch simulator.

All values that define business rules, map geometry, or file locations live
here so that they can be adjusted in one place.
"""

# ---------------------------------------------------------------------------
# Map geometry
# ---------------------------------------------------------------------------
MAP_SIZE = 800                      # Coordinate system is 0..800 on both axes
CELL_SIZE = 100                     # Each grid cell is 100x100 units
GRID_DIM = MAP_SIZE // CELL_SIZE    # 8x8 grid (64 cells)
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# ---------------------------------------------------------------------------
# Funds and rider recruitment
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 0                   # Funds at system startup
RECRUIT_THRESHOLD = 300             # Recruit a rider when funds >= this value
RECRUIT_COST = 300                  # Funds consumed by recruiting one rider
ORDER_FEE = 100                     # Funds collected for each accepted order

# ---------------------------------------------------------------------------
# Rider behaviour
# ---------------------------------------------------------------------------
DEFAULT_SPEED = 10                  # Movement speed in units per tick
HUB_POSITION = (400, 400)           # Spawn point of newly recruited riders (map centre)
MAX_ORDERS_PER_RIDER = 3            # Load cap used by the assignment algorithm
LOAD_PENALTY = 200                  # Distance penalty per already-held order
MAX_WAIT_TICKS = 3                  # Ticks a rider may wait before forcing through
MAX_LOG_ENTRIES = 1000              # Per-rider event log size limit (memory bound)

# ---------------------------------------------------------------------------
# Simulation control
# ---------------------------------------------------------------------------
MAX_BATCH_TICKS = 1000              # Upper bound for the "tick N" command

# ---------------------------------------------------------------------------
# Persistence and logging
# ---------------------------------------------------------------------------
STATE_FILE_VERSION = 1
DEFAULT_LOG_FILE = "dispatch.log"
DEFAULT_STATE_FILE = "dispatch_state.json"
