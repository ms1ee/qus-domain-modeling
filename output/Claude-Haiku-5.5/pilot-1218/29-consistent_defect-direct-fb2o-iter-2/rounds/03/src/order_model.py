"""Order data model and coordinate conversion.

Input coordinates in the range 0-1000 are converted to the top-left corner of
the grid cell that contains them, so that every restaurant and customer point
lies on a street intersection. Values beyond the 800-unit map (800-1000) fall
into the last cell.
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

GRID_CELL = 100
MAX_CELL_INDEX = 7
COORD_MIN = 0
COORD_MAX = 1000


def snap_to_grid(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Args:
        value: Integer coordinate in the range 0-1000.

    Returns:
        ``min(value // 100, 7) * 100``.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    _check_coordinate(value, "coordinate")
    return min(value // GRID_CELL, MAX_CELL_INDEX) * GRID_CELL


def _check_coordinate(value: Any, label: str) -> None:
    """Validate a single coordinate value.

    Args:
        value: Value to validate.
        label: Human readable name used in error messages.

    Raises:
        ValueError: If the value is not an int or is outside 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} {value!r} is not an integer")
    if not COORD_MIN <= value <= COORD_MAX:
        raise ValueError(
            f"{label} {value} is outside the valid range {COORD_MIN}-{COORD_MAX}")


def _validate_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate an (x, y) pair of integer coordinates.

    Args:
        point: Pair of coordinates.
        label: Name of the point used in error messages.

    Returns:
        The validated point as a tuple of ints.

    Raises:
        ValueError: If the point is malformed or any coordinate is invalid.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} location must be an (x, y) pair") from None
    _check_coordinate(x, f"{label} x")
    _check_coordinate(y, f"{label} y")
    return int(x), int(y)


def _now() -> int:
    """Return the current simulation tick from the global store."""
    return globalvar.get_value("time", 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        res_input: Raw restaurant coordinate as entered by the user.
        cus_input: Raw customer coordinate as entered by the user.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        created_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned to a rider.
        accepted_time: Tick at which the rider started the pickup trip.
        pickup_time: Tick at which the rider reached the restaurant.
        completed_time: Tick at which the order was delivered.
    """

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant location as (x, y), each in 0-1000.
            cus_pos: Customer location as (x, y), each in 0-1000.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        self.res_input = _validate_point(res_pos, "restaurant")
        self.cus_input = _validate_point(cus_pos, "customer")
        self.res_pos = (snap_to_grid(self.res_input[0]),
                        snap_to_grid(self.res_input[1]))
        self.cus_pos = (snap_to_grid(self.cus_input[0]),
                        snap_to_grid(self.cus_input[1]))
        Order._id_counter += 1
        self.id = Order._id_counter
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.created_time = _now()
        self.assigned_time: Optional[int] = None
        self.accepted_time: Optional[int] = None
        self.pickup_time: Optional[int] = None
        self.completed_time: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the assignment of this order to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.assigned_time = _now()
        self.status = "assigned"

    def complete(self, completed_time: Optional[int] = None) -> None:
        """Mark the order as delivered.

        Args:
            completed_time: Tick of delivery; defaults to the current tick.
        """
        self.status = "completed"
        self.completed_time = _now() if completed_time is None else completed_time

    @property
    def distance(self) -> int:
        """Manhattan distance between the restaurant and the customer."""
        return (abs(self.res_pos[0] - self.cus_pos[0])
                + abs(self.res_pos[1] - self.cus_pos[1]))

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.created_time

    @property
    def efficiency(self) -> float:
        """Delivery efficiency in distance units per tick (0.0 if unknown)."""
        taken = self.time_taken
        if taken is None:
            return 0.0
        return round(self.distance / max(taken, 1), 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "res_input": list(self.res_input),
            "cus_input": list(self.cus_input),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_time": self.created_time,
            "assigned_time": self.assigned_time,
            "accepted_time": self.accepted_time,
            "pickup_time": self.pickup_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r})"
