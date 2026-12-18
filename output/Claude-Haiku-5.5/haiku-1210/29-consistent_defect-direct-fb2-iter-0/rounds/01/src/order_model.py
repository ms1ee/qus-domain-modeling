"""Order data model and coordinate conversion utilities.

User input is in the range 0-1000. Coordinates are clamped to the 0-800 map
and snapped to the top-left corner of their 100x100 grid cell, so a value such
as 250 becomes 200.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

CELL_SIZE = 100
MAP_SIZE = 800
INPUT_MIN = 0
INPUT_MAX = 1000

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]

_ORDER_IDS = itertools.count(1)


def validate_coordinate(value: Any) -> int:
    """Validate a single user coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        ValueError: If the value is not an integer or is outside 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Coordinate {value!r} is not an integer.")
    if not INPUT_MIN <= value <= INPUT_MAX:
        raise ValueError(
            f"Coordinate {value} is out of range {INPUT_MIN}-{INPUT_MAX}."
        )
    return value


def snap_to_grid(value: int) -> int:
    """Snap a coordinate to the top-left corner of its grid cell.

    Values outside 0-800 are clamped to the map first.

    Args:
        value: Integer coordinate.

    Returns:
        ``(value // 100) * 100`` clamped to the map range.
    """
    clamped = max(0, min(int(value), MAP_SIZE))
    return min((clamped // CELL_SIZE) * CELL_SIZE, MAP_SIZE)


def to_grid_point(point: Sequence[Any]) -> Point:
    """Validate an (x, y) pair and convert it to a grid point.

    Args:
        point: Sequence of two coordinates.

    Returns:
        The snapped (x, y) grid point.

    Raises:
        ValueError: If the sequence length or any coordinate is invalid.
    """
    if len(point) != 2:
        raise ValueError("A location must have exactly two coordinates (x, y).")
    x = validate_coordinate(point[0])
    y = validate_coordinate(point[1])
    return snap_to_grid(x), snap_to_grid(y)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _validated_pair(point: Sequence[Any]) -> Point:
    """Validate an (x, y) pair without snapping it."""
    if len(point) != 2:
        raise ValueError("A location must have exactly two coordinates (x, y).")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant location as entered by the user.
        raw_customer: Customer location as entered by the user.
        restaurant_pos: Restaurant location snapped to the grid.
        customer_pos: Customer location snapped to the grid.
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        created_tick: Simulation tick at which the order started.
        completed_tick: Simulation tick at delivery, or None.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(
        self,
        res_pos: Sequence[Any],
        cus_pos: Sequence[Any],
        created_tick: Optional[int] = None,
    ) -> None:
        """Create an order from restaurant and customer locations.

        Args:
            res_pos: Restaurant (x, y) in user coordinates (0-1000).
            cus_pos: Customer (x, y) in user coordinates (0-1000).
            created_tick: Start tick; defaults to the current simulation tick.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        self.raw_restaurant = _validated_pair(res_pos)
        self.raw_customer = _validated_pair(cus_pos)
        self.restaurant_pos: Point = (
            snap_to_grid(self.raw_restaurant[0]),
            snap_to_grid(self.raw_restaurant[1]),
        )
        self.customer_pos: Point = (
            snap_to_grid(self.raw_customer[0]),
            snap_to_grid(self.raw_customer[1]),
        )
        self.id = next(_ORDER_IDS)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        if created_tick is None:
            created_tick = globalvar.get_value("current_tick", 0)
        self.created_tick = created_tick
        self.completed_tick: Optional[int] = None
        self.distance = manhattan(self.restaurant_pos, self.customer_pos)

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to ``rider_id``."""
        self.rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at ``tick``."""
        self.status = STATUS_COMPLETED
        self.completed_tick = tick

    def time_taken(self) -> Optional[int]:
        """Return ticks from start to completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency as distance units per tick.

        Returns None while the order is unfinished or took zero ticks.
        """
        taken = self.time_taken()
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant_pos": list(self.restaurant_pos),
            "customer_pos": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken(),
        }
