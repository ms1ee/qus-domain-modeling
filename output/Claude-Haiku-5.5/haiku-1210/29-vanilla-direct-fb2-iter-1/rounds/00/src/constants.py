"""Shared constants and coordinate helpers for the dispatch simulator.

All map geometry, rider parameters, state enumerations and default
configuration values live here so that every module agrees on them.
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Map geometry
# ---------------------------------------------------------------------------
MAP_SIZE: int = 800            # Coordinates range over 0..800 on both axes
CELL_SIZE: int = 100           # Each grid cell is 100x100 units
GRID_CELLS: int = 8            # 8x8 grid of cells
HALF_CELL: int = CELL_SIZE // 2

# ---------------------------------------------------------------------------
# Funds and recruitment
# ---------------------------------------------------------------------------
INITIAL_FUNDS: int = 1000
RECRUIT_MIN_FUNDS: int = 300   # Recruitment requires funds >= 300
RECRUIT_COST: int = 300        # Deducted from funds per recruited rider
DELIVERY_FEE: int = 50         # Credited to funds when an order is delivered

# ---------------------------------------------------------------------------
# Rider parameters
# ---------------------------------------------------------------------------
RIDER_START_X: int = 435
RIDER_START_Y: int = 385
RIDER_SPEED: int = 10          # Units per tick
MAX_RIDER_LOG_ENTRIES: int = 5000

# Rider states
STATE_IDLE: int = 0
STATE_PICKING_UP: int = 1
STATE_DELIVERING: int = 2
STATE_NAMES: dict[int, str] = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Order statuses
ORDER_PENDING: str = "pending"
ORDER_ASSIGNED: str = "assigned"
ORDER_PICKING_UP: str = "picking_up"
ORDER_DELIVERING: str = "delivering"
ORDER_COMPLETED: str = "completed"

# Default configuration (overridable through a JSON configuration file)
DEFAULT_CONFIG: dict[str, Any] = {
    "initial_funds": INITIAL_FUNDS,
    "recruit_min_funds": RECRUIT_MIN_FUNDS,
    "recruit_cost": RECRUIT_COST,
    "delivery_fee": DELIVERY_FEE,
    "rider_speed": RIDER_SPEED,
}


def validate_coordinate(value: Any, label: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: The value to validate.
        label: Human-readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is outside 0..800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(
            f"{label} must be between 0 and {MAP_SIZE}, got {value}"
        )
    return value


def grid_center(value: int) -> int:
    """Convert a raw coordinate to the center of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``. Values at or beyond
    the far map edge are clamped into the last cell so that 800 maps to 750.

    Args:
        value: Raw coordinate on one axis.

    Returns:
        Center coordinate of the containing cell along that axis.
    """
    index = min(max(int(value) // CELL_SIZE, 0), GRID_CELLS - 1)
    return index * CELL_SIZE + HALF_CELL
