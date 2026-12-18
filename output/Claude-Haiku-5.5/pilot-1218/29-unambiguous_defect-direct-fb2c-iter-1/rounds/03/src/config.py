"""Global configuration constants for the food delivery dispatch simulator."""

# Map geometry
MAP_SIZE = 800          # Map is 800x800 units
CELL_SIZE = 100         # Each grid cell is 100x100 units
GRID_CELLS = 8          # 8x8 cells
COORD_STEP = 100        # Spacing of the street lattice (locations at multiples of 100)

# Economy and resources
INITIAL_FUNDS = 10000   # Starting system funds
RIDER_COST = 1000       # Cost deducted per recruited rider
MAX_RIDERS = 20         # Upper bound on the rider pool

# Initial rider attributes (PRD 2.1)
DEFAULT_RIDER_X = 435
DEFAULT_RIDER_Y = 385
DEFAULT_RIDER_SPEED = 10   # units per tick
MIN_SPEED = 1              # Allowed speed range for explicitly configured riders
MAX_SPEED = 20

# Dispatch parameters
MAX_ORDERS_PER_RIDER = 3   # Maximum queued orders per rider
LOAD_PENALTY = 200         # Distance penalty added per already-queued order

# Persistence and simulation
DATA_FILE = "dispatch_state.json"
SIMULATION_STEP_LIMIT = 1000  # Maximum ticks advanced by one 'step' command
