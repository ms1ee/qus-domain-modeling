"""Static configuration parameters for the food delivery dispatch simulator.

Values in this module can be overridden at start-up through a JSON
configuration file (see ``system.load_config``). Other modules access these
values as attributes of this module (``config.X``) so that overrides take
effect everywhere.
"""

# Map geometry: an 8x8 grid of 100x100 cells covering an 800x800 area.
GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE

# Economy parameters.
INITIAL_FUNDS = 2000
RECRUIT_COST = 150
DELIVERY_FEE = 40

# Rider and order capacity parameters.
MAX_RIDERS = 15
MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 50
DEFAULT_RIDER_SPEED = 10
RIDER_SPEED_RANGE = (DEFAULT_RIDER_SPEED, DEFAULT_RIDER_SPEED)

# Simulation pacing: number of ticks advanced after each interactive command.
TICKS_PER_COMMAND = 1

# File names used by the command-line application.
DEFAULT_CONFIG_FILE = "config.json"
DEFAULT_STATE_FILE = "state.json"
