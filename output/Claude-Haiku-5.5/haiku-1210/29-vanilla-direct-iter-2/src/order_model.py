"""Order data model with coordinate validation and grid-center conversion."""

import itertools
import math
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]


def validate_coordinate(value: Any) -> int:
    """Validate a single coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an integer.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
    return value


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the center of its 100-unit grid cell.

    Implements ``center = (value // 100) * 100 + 50``. Values equal to 800 are
    clamped into the last cell so the result stays on the map.

    Args:
        value: Integer coordinate in range 0-800.

    Returns:
        Center coordinate of the containing cell.
    """
    clamped = min(max(value, 0), MAP_SIZE - 1)
    return (clamped // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


def to_cell_point(point: Sequence[int]) -> Point:
    """Convert an ``(x, y)`` point to its grid-cell center point."""
    x, y = point
    return to_cell_center(x), to_cell_center(y)


def _validate_point(point: Sequence[Any], label: str) -> Point:
    """Validate an ``(x, y)`` point and return it as integers."""
    if len(point) != 2:
        raise ValueError(f"{label} location must have exactly 2 coordinates")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell center point.
        cus_pos: Customer grid-cell center point.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        complete_time: Tick at which the order was completed, or None.
        distance: Euclidean distance between restaurant and customer centers.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: Optional[int] = None) -> None:
        """Create an order and convert its coordinates to cell centers.

        Args:
            res_pos: Restaurant ``(x, y)`` in range 0-800.
            cus_pos: Customer ``(x, y)`` in range 0-800.
            start_time: Creation tick; defaults to the current global tick.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        self.raw_res_pos: Point = _validate_point(res_pos, "restaurant")
        self.raw_cus_pos: Point = _validate_point(cus_pos, "customer")
        self.id: int = next(Order._id_counter)
        self.res_pos: Point = to_cell_point(self.raw_res_pos)
        self.cus_pos: Point = to_cell_point(self.raw_cus_pos)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        if start_time is None:
            start_time = globalvar.get_value("tick", 0)
        self.start_time: int = start_time
        self.complete_time: Optional[int] = None
        self.distance: float = round(math.hypot(
            self.res_pos[0] - self.cus_pos[0],
            self.res_pos[1] - self.cus_pos[1]), 2)

    def assign_to(self, rider_id: int) -> None:
        """Record that this order was assigned to the rider ``rider_id``."""
        self.rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered at the given tick."""
        self.status = STATUS_COMPLETED
        self.complete_time = tick

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not yet completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "raw_res_pos": list(self.raw_res_pos),
            "raw_cus_pos": list(self.raw_cus_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }
