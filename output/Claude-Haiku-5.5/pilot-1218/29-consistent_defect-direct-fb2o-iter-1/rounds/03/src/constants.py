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

# Rider state enumeration (§3.2): 0=idle, 1=picking up, 2=delivering.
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
# Riders start at the cell centre of (400, 400) per the §3.4 rule
# center = (grid // 100) * 100 + 50, i.e. (450, 450).
DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_fund_threshold": 300,
    "rider_cost": 500,
    "rider_speed": 10,
    "initial_rider_x": 450,
    "initial_rider_y": 450,
    "max_wait_ticks": 3,
}
