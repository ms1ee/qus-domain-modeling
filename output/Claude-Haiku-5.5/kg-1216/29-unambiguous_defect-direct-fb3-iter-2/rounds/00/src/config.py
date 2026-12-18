"""Configuration constants for the food delivery dispatch simulator.

All tunable parameters live here so that the simulator can be adjusted
without touching the core logic.
"""

# Map geometry
MAP_SIZE = 800                      # Coordinate range is 0..MAP_SIZE
CELL_SIZE = 100                     # Each grid cell is 100x100 units
GRID_SIZE = MAP_SIZE // CELL_SIZE   # 8 cells per axis (8x8 grid)
DISPLAY_UNIT = 50                   # ASCII map resolution (units per character)

# Economy
INITIAL_FUNDS = 10000
RECRUIT_COST = 500
DELIVERY_FEE = 40

# Riders
MAX_RIDERS = 12
RIDER_SPEED = 50                    # Units moved per tick
RIDER_CAPACITY = 3                  # Maximum orders queued on a single rider
LOAD_PENALTY = 200                  # Distance-equivalent penalty per queued order
MAX_STALL_TICKS = 3                 # Ticks a rider yields before forcing through

# Persistence and logging
DEFAULT_STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"
