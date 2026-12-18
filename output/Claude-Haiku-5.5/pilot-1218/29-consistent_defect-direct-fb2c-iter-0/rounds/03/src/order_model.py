"""Order data model and coordinate conversion helpers.

Input coordinates (0-1000) are converted to the top-left corner of their
100x100 grid cell. The resulting points are street intersections on the
800x800 map.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
COORD_MIN = 0
COORD_MAX = 1000

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"
ACTIVE_STATUSES = (ORDER_ASSIGNED, ORDER_PICKING_UP, ORDER_DELIVERING)

_id_counter = itertools.count(1)

Point = Tuple[int, int]


def to_grid_corner(value: int) -> int:
    """Snap a coordinate down to the top-left corner of its grid cell.

    The value is clamped to the map range [0, 800] first, so out-of-map
    inputs land on the nearest map edge.

    Args:
        value: Raw coordinate.

    Returns:
        Multiple of 100 within [0, 800].
    """
    clamped = max(0, min(int(value), MAP_SIZE))
    return (clamped // CELL_SIZE) * CELL_SIZE


def transform_point(x: int, y: int) -> Point:
    """Convert a raw (x, y) input into a grid-corner point.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple (grid_x, grid_y).
    """
    return to_grid_corner(x), to_grid_corner(y)


def grid_center(value: int) -> int:
    """Return the center of the grid cell containing ``value``.

    Implements ``center = (value // 100) * 100 + 50``.

    Args:
        value: Coordinate in the map range.

    Returns:
        Center coordinate of the containing cell.
    """
    clamped = max(0, min(int(value), MAP_SIZE - 1))
    return (clamped // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        |ax - bx| + |ay - by|.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        accepted_time: Tick at which the rider accepted the order.
        completed_time: Tick at which the order was delivered.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates [x, y].
            cus_pos: Customer coordinates [x, y].
        """
        self.id: int = next(_id_counter)
        self.raw_res_pos: Point = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos: Point = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos: Point = transform_point(*self.raw_res_pos)
        self.cus_pos: Point = transform_point(*self.raw_cus_pos)
        self.status: str = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("time", 0))
        self.accepted_time: Optional[int] = None
        self.completed_time: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list. The rider's ``move()`` method then records the
        ``accepted_order`` event.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def distance(self) -> int:
        """Return the Manhattan distance from restaurant to customer."""
        return manhattan(self.res_pos, self.cus_pos)

    def time_taken(self) -> Optional[int]:
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency in distance units per tick.

        Returns:
            Distance divided by time taken, rounded to two decimals, or None
            when the order is unfinished or completed in zero ticks.
        """
        taken = self.time_taken()
        if not taken:
            return None
        return round(self.distance() / taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant_input": list(self.raw_res_pos),
            "customer_input": list(self.raw_cus_pos),
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "accepted_time": self.accepted_time,
            "completed_time": self.completed_time,
            "distance": self.distance(),
            "time_taken": self.time_taken(),
            "efficiency": self.efficiency(),
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status}, "
                f"res={self.res_pos}, cus={self.cus_pos})")
