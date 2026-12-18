"""Shared constants and default configuration for the dispatch simulator."""

import os

# Map geometry ---------------------------------------------------------------
MAP_SIZE = 800          # Map spans 800x800 units
CELL_SIZE = 100         # Each grid cell is 100x100 units
GRID_SIZE = 8           # 8x8 cells (64 in total)
NODE_STEP = 100         # Streets and intersections lie on multiples of 100
COORD_MIN = 0           # Valid user coordinate range
COORD_MAX = MAP_SIZE

# Economy and fleet ----------------------------------------------------------
INITIAL_FUNDS = 5000
RECRUITMENT_COST = 500
MAX_RIDERS = 20
DEFAULT_RIDER_SPEED = 50         # Units travelled per tick (reasonable: half a block)
MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 200               # Distance-equivalent penalty per queued order
DELIVERY_FEE = 300               # Income earned per completed delivery
MAX_WAIT_TICKS = 1000

# Files ----------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
CONFIG_FILE = os.path.join(PROJECT_ROOT, "config.json")
LOG_FILE = os.path.join(PROJECT_ROOT, "dispatch.log")

RIDER_STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
