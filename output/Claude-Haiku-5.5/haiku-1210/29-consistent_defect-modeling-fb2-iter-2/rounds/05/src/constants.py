"""Shared constants for the food delivery dispatch simulator.

All modules import their fixed parameters from this file so that the
map geometry, rider rules and recruitment policy are defined in one place.
"""

# Map geometry (800x800 units, 100-unit cells, 8x8 cells).
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
DISPLAY_STEP = 50  # Resolution of the ASCII map (17x17 characters).

# Accepted range for user-entered coordinates.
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

# Rider start position: a point on a road.  Integer-hundred points are
# restaurant/customer locations, so the rider starts on the vertical street
# x = 400 between two intersections.
RIDER_START_X = 400
RIDER_START_Y = 450

# Order status values.
ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"
# Orders that still need rider work (queued, assigned or in progress).
ACTIVE_ORDER_STATUSES = (ORDER_PENDING, ORDER_ASSIGNED,
                         ORDER_PICKING_UP, ORDER_DELIVERING)

# Overridable system parameters (can be customised through config.json).
# rider_speed: initial rider attribute from the PRD (10 units/tick).
DEFAULT_SETTINGS = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
}

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_RUN_TICKS = 10000
MAX_MANUAL_TICKS = 1000
