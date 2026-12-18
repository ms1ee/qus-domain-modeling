"""Shared constants for the food delivery dispatch simulator.

All values here are defaults. Many of them can be overridden at startup via
the JSON configuration file (see ``system.SystemManager.load_config``).
"""

# Map geometry: 800x800 units, 100x100 unit cells, 8x8 cells.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8

# Accepted user-input coordinate range (inputs above the map edge are clamped).
INPUT_MIN = 0
INPUT_MAX = 1000

# Rider state enumeration.
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Default system parameters. Copied into the global "config" entry at startup.
# The initial rider attributes (§2.1) specify a speed of 10 units/tick.
DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_fund_threshold": 300,
    "rider_cost": 500,
    "rider_speed": 10,
    "initial_rider_x": 400,
    "initial_rider_y": 400,
    "max_wait_ticks": 3,
}
