"""Configuration constants for the food delivery dispatch simulator.

All tunable parameters live here so that the rest of the program can stay
free of magic numbers. A JSON configuration file may override the funding
and recruitment parameters at start-up (see ``system.init_system``).
"""

# ---------------------------------------------------------------------------
# Map geometry
# ---------------------------------------------------------------------------
MAP_SIZE = 800            # Coordinate system is 0..800 on both axes.
CELL_SIZE = 100           # Each grid cell is 100 x 100 units.
GRID_DIM = 8              # 8 x 8 cells (64 in total).
MIN_COORD = 0
MAX_COORD = MAP_SIZE
MAP_DRAW_STEP = 50        # One ASCII character represents 50 units.

# ---------------------------------------------------------------------------
# Economics and fleet size
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 5000      # Start-up funds of the system.
RIDER_RECRUIT_COST = 800  # Fixed cost deducted for every recruited rider.
DELIVERY_FEE = 300        # Income credited for every completed delivery.
MAX_RIDERS = 10           # Upper bound on simultaneously employed riders.

# ---------------------------------------------------------------------------
# Rider behaviour
# ---------------------------------------------------------------------------
RIDER_SPEEDS = (40, 50, 60)   # Speeds (units per tick) assigned round-robin.
LOAD_PENALTY = 300            # Distance penalty per already-assigned order.
WAIT_LIMIT = 3                # Ticks a rider yields before forcing a pass.

# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------
DEFAULT_STATE_FILE = "dispatch_state.json"
DEFAULT_CONFIG_FILE = "dispatch_config.json"
