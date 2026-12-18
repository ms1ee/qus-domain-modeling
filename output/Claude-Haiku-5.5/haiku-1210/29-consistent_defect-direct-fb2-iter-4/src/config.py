"""System-wide configuration constants for the dispatch simulator."""

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 grid
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Funds and recruitment
INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500

# Rider parameters (initial rider attributes per PRD section 2.1).
# (400, 400) is an intersection, so it lies on a street.
RIDER_SPEED = 10
RIDER_START_X = 400
RIDER_START_Y = 400

# ASCII map rendering: one character per 50 units
DISPLAY_STEP = 50
