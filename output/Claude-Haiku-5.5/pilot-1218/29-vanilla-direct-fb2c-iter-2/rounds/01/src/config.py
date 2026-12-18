"""Shared constants, enumerations and coordinate helpers for the dispatch simulator.

All other modules import their fixed parameters from this module so that the
business rules (map size, recruitment cost, rider speed, ...) live in one place.
"""

import math

# ---------------------------------------------------------------------------
# Map and coordinate system
# ---------------------------------------------------------------------------
MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 grid

# ---------------------------------------------------------------------------
# System parameters
# ---------------------------------------------------------------------------
INITIAL_FUNDS = 1000
RIDER_RECRUIT_COST = 300
RIDER_SPAWN_POS = (435, 385)
RIDER_SPEED = 10
MAX_ORDERS_PER_RIDER = 3
MAX_SIM_TICKS = 10000
DEFAULT_STATE_FILE = "dispatch_state.json"

# ---------------------------------------------------------------------------
# Rider state enumeration
# ---------------------------------------------------------------------------
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# ---------------------------------------------------------------------------
# Order status values
# ---------------------------------------------------------------------------
ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"


def system_parameters() -> dict:
    """Return the fixed system parameters as a JSON-serialisable dictionary.

    Returns:
        dict: Mapping of parameter name to value.
    """
    return {
        "map_size": MAP_SIZE,
        "cell_size": CELL_SIZE,
        "grid_cells": GRID_CELLS,
        "initial_funds": INITIAL_FUNDS,
        "rider_recruit_cost": RIDER_RECRUIT_COST,
        "rider_spawn_pos": list(RIDER_SPAWN_POS),
        "rider_speed": RIDER_SPEED,
        "max_orders_per_rider": MAX_ORDERS_PER_RIDER,
        "max_sim_ticks": MAX_SIM_TICKS,
    }


def to_cell_center(value: int) -> int:
    """Convert a single coordinate to the centre of its grid cell.

    Uses ``center = (value // 100) * 100 + 50`` with the cell index clamped to
    the valid range so that boundary values such as 800 remain on the map.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        int: Centre coordinate of the containing cell.
    """
    index = int(value) // CELL_SIZE
    index = min(max(index, 0), GRID_CELLS - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def to_cell_center_point(point) -> tuple:
    """Convert an ``(x, y)`` point to the centre of its grid cell.

    Args:
        point: Sequence of two coordinates.

    Returns:
        tuple: ``(center_x, center_y)``.
    """
    return (to_cell_center(point[0]), to_cell_center(point[1]))


def is_valid_coordinate(value) -> bool:
    """Check that a value is an integer within the map range 0-800.

    Args:
        value: Candidate coordinate.

    Returns:
        bool: True when the value is a valid map coordinate.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    return 0 <= value <= MAP_SIZE


def is_on_street(x: int, y: int) -> bool:
    """Return True when the point lies on a street (a grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        bool: True if x or y is aligned with a grid line.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def euclidean(a, b) -> float:
    """Euclidean distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        float: The straight-line distance.
    """
    return math.hypot(a[0] - b[0], a[1] - b[1])
