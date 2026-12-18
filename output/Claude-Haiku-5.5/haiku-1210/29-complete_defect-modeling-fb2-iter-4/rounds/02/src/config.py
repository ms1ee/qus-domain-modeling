"""Central configuration constants for the food delivery dispatch simulator.

All tunable system parameters live here so they can be adjusted in one place.
"""

# Map geometry
MAP_SIZE = 800          # Coordinate space is 0..800 on both axes
CELL_SIZE = 100         # Each grid cell is 100 x 100 units
GRID_SIZE = 8           # 8 x 8 cells (64 total)
MIN_COORD = 0
MAX_COORD = 800

# Economy and recruitment
INITIAL_FUNDS = 300         # Funds available at startup (allows first hire)
RECRUIT_THRESHOLD = 300     # Funds needed to trigger automatic rider recruitment
RIDER_HIRE_COST = 300       # Funds deducted when a rider is hired (assumption)
DELIVERY_FEE = 100          # Funds earned per completed delivery (assumption)

# Riders
DEFAULT_RIDER_SPEED = 10    # Units travelled per tick
INITIAL_POSITION = (400, 400)  # Newly created riders start at the map center (on a street line)
LOAD_PENALTY = 200          # Distance penalty per already-assigned order (load balancing)

# Misc
MAX_HISTORY = 200
DEFAULT_SAVE_FILE = "dispatch_state.json"
