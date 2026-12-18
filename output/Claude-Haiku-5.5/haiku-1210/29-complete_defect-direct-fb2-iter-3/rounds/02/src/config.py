"""System-wide constants and tunable parameters.

Other modules read these values as attributes of this module (for example
``config.DEFAULT_SPEED``) so that values overridden at runtime through the
persistence layer take effect immediately.
"""

# Map geometry (units are integer coordinate units).
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = 50
COORD_MIN = 0
COORD_MAX = 800

# Rider spawn position: the centre of the map.
RIDER_SPAWN_X = 400
RIDER_SPAWN_Y = 400

# Economy and dispatch parameters.
INITIAL_FUNDS = 300
RECRUIT_THRESHOLD = 300   # funds needed to automatically recruit a rider
HIRE_COST = 300           # funds deducted when a rider is recruited
ORDER_FEE = 100           # funds credited when an order is delivered
DEFAULT_SPEED = 10        # units per tick
LOAD_PENALTY = 200        # extra score per queued order when choosing a rider

# Deadlock avoidance: ticks a rider waits behind a parked rider before
# it ignores the blockage and proceeds.
MAX_BLOCKED_TICKS = 3
