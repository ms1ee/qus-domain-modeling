"""Shared constants for the food delivery dispatch simulator."""

# Map geometry: 800x800 units divided into 8x8 cells of 100x100 units.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8

# Rider parameters (initial attributes from the PRD recruitment rule).
RIDER_SPEED = 10
# Riders spawn on a road point at the centre of a grid cell (PRD §3.4).
RIDER_START_X = 450
RIDER_START_Y = 450

# Input limits used for validation.
MAX_INPUT_COORD = 1000
MAX_TICKS_PER_COMMAND = 10000

# Default file used by the `save` command.
DEFAULT_STATE_FILE = "dispatch_state.json"
