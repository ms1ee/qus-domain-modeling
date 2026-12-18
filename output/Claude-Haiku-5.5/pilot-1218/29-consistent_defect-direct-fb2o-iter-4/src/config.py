"""Central configuration constants for the food delivery dispatch simulator.

Values defined here are defaults. Selected values may be overridden at start-up
through a JSON parameter file (see ``persistence.load_parameters``).
"""

# ---------------------------------------------------------------------------
# Map geometry
# ---------------------------------------------------------------------------
MAP_SIZE = 800                      # 800 x 800 coordinate system
CELL_SIZE = 100                     # each grid cell is 100 x 100 units
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 grid (64 cells)

# ASCII display: 16 x 16 characters, each character covers 50 units
DISPLAY_GRID = 16
DISPLAY_UNIT = MAP_SIZE // DISPLAY_GRID

# ---------------------------------------------------------------------------
# User input validation
# ---------------------------------------------------------------------------
INPUT_MIN = 0
INPUT_MAX = 1000

# ---------------------------------------------------------------------------
# Funds and recruitment
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500

# ---------------------------------------------------------------------------
# Rider parameters (initial attributes from PRD 2.1)
# ---------------------------------------------------------------------------
RIDER_SPEED = 10            # units per tick
# Initial location: the (400, 400) spawn point is an integer-hundreds point,
# which PRD 3.2 reserves for restaurants/customers. Riders must start on a
# road, so the cell-centre rule (value // 100) * 100 + 50 is applied: (450, 450).
RIDER_START_X = 450
RIDER_START_Y = 450
MAX_WAIT_TICKS = 3          # ticks a rider yields before forcing progress (deadlock avoidance)
MAX_LOG_ENTRIES = 5000      # per-rider log cap to keep memory bounded on long runs

# ---------------------------------------------------------------------------
# Simulation limits
# ---------------------------------------------------------------------------
MAX_TICKS_PER_ORDER = 10000

# ---------------------------------------------------------------------------
# Persistence and interaction
# ---------------------------------------------------------------------------
PARAM_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
HISTORY_LIMIT = 100
