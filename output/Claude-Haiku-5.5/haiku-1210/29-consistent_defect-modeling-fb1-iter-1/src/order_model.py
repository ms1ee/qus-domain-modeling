"""Order data model.

An Order holds the snapped restaurant and customer positions, its lifecycle
status and its timing / efficiency records.
"""

import itertools
from typing import Any, Dict, Optional, Sequence

from globalvar import get_value
from path_planner import Point, manhattan, snap_to_cell

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

COORD_VALIDATION_MIN = 0
COORD_VALIDATION_MAX = 1000


def validate_point(point: Sequence[Any]) -> Point:
    """Validate an ``(x, y)`` coordinate pair.

    Args:
        point: Sequence with two integer coordinates in the range 0-1000.

    Returns:
        The validated point as a tuple of ints.

    Raises:
        ValueError: If the length is wrong, a value is not an integer, or a
            value is outside the allowed range.
    """
    if len(point) != 2:
        raise ValueError("a point needs exactly two coordinates")
    result = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not COORD_VALIDATION_MIN <= value <= COORD_VALIDATION_MAX:
            raise ValueError(
                f"coordinate {value} is out of range "
                f"({COORD_VALIDATION_MIN}-{COORD_VALIDATION_MAX})"
            )
        result.append(value)
    return result[0], result[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid position (center of its cell).
        cus_pos: Customer grid position (center of its cell).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was assigned.
        completion_time: Tick at which delivery finished.
        distance: Manhattan delivery distance between restaurant and customer.
        time_taken: Ticks between assignment and completion.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in the range 0-1000.
            cus_pos: Customer coordinates ``(x, y)`` in the range 0-1000.

        Raises:
            ValueError: If either coordinate pair is invalid.
        """
        self.id: int = next(Order._id_sequence)
        self.raw_restaurant: Point = validate_point(res_pos)
        self.raw_customer: Point = validate_point(cus_pos)
        self.res_pos: Point = snap_to_cell(*self.raw_restaurant)
        self.cus_pos: Point = snap_to_cell(*self.raw_customer)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance: float = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider and record the start time.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.start_time = get_value("tick", 0)

    def start_pickup(self) -> None:
        """Mark that the rider is on the way to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self) -> None:
        """Mark that the rider has picked up the food and is delivering."""
        self.status = STATUS_DELIVERING

    def complete(self) -> None:
        """Mark the order as delivered and compute timing data."""
        now = get_value("tick", 0)
        self.status = STATUS_COMPLETED
        self.completion_time = now
        start = self.start_time if self.start_time is not None else now
        self.time_taken = now - start

    @property
    def efficiency(self) -> Optional[float]:
        """Distance covered per tick, or None if the order is not completed."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
