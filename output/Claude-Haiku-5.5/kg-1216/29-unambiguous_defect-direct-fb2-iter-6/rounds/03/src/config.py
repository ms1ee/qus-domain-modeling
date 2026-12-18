"""Configuration constants for the food delivery dispatch simulator.

Numeric values defined in this module may be overridden at startup from a
JSON file (see ``system.load_parameters``). Only upper-case numeric names
defined here are accepted as overrides.
"""

# Map geometry: an 8x8 grid of 100x100 cells on an 800x800 coordinate system.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
INTERSECTION_STEP = 100

# Economy
INITIAL_FUNDS = 5000
RIDER_RECRUIT_COST = 300
OPERATING_COST_PER_RIDER_TICK = 1
DELIVERY_FEE = 80
MAX_RIDERS = 20

# Rider behaviour
RIDER_BASE_SPEED = 10          # units per tick, same for every rider
RIDER_SPEED_STEP = 0           # no per-rider speed variation
MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 150             # distance penalty per already-assigned order
