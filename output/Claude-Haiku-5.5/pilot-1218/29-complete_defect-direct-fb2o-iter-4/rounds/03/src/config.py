"""Static constants and tunable settings for the food delivery dispatch simulator.

Grid geometry constants are fixed by the PRD. The ``settings`` dictionary holds
tunable parameters that may be overridden by the JSON configuration file.
"""

# ---------------------------------------------------------------------------
# Map geometry (PRD 3.4)
# ---------------------------------------------------------------------------
MAP_SIZE = 800            # Map is 800x800 coordinate units.
CELL_SIZE = 100           # Each grid cell is 100x100 units.
GRID_DIM = MAP_SIZE // CELL_SIZE  # 8x8 grid (64 cells).
MIN_COORD = 0
MAX_COORD = MAP_SIZE

# ---------------------------------------------------------------------------
# Fixed runtime constants
# ---------------------------------------------------------------------------
# Newly recruited riders start at a street intersection on the first cell boundary.
RIDER_SPAWN_POSITION = (100, 100)
LOG_FILE = "dispatch.log"
CONFIG_FILE = "dispatch_config.json"

# ---------------------------------------------------------------------------
# Tunable parameters (may be overridden by CONFIG_FILE)
# ---------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "initial_funds": 300,       # Funds available at system startup.
    "recruit_threshold": 300,   # A new rider is recruited when funds >= this value.
    "recruit_cost": 300,        # Funds consumed by recruiting one rider.
    "delivery_fee": 100,        # Funds credited for each completed delivery.
    "rider_speed": 10,          # Default rider speed in units per tick.
    "load_penalty": 150,        # Distance-equivalent penalty per active order on a rider.
    "max_stall_ticks": 3,       # Ticks a rider may wait for a blocked cell before proceeding.
    "history_file": ".dispatch_history",
    "state_file": "dispatch_state.json",
}

# Live settings used by all modules. Mutated in place by persistence.load_config.
settings = dict(DEFAULT_SETTINGS)
