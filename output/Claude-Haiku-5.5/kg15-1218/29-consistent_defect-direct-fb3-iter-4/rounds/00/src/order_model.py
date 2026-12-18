"""Order data model.

An order is described by the restaurant and customer positions. Input
coordinates are transformed to the top-left corner of their grid cell.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
INPUT_MIN = 0
INPUT_MAX = 1000

Point = Tuple[int, int]

_order_ids = itertools.count(1)


def to_grid_origin(point: Sequence[int]) -> Point:
    """Convert a user coordinate pair to the top-left corner of its cell.

    Coordinates above the map size are clamped to ``MAP_SIZE``.

    Args:
        point: Pair ``(x, y)`` of integers.

    Returns:
        The transformed ``(x, y)`` pair.

    Raises:
        ValueError: If the point is malformed, not integer, or out of range.
    """
    if len(point) != 2:
        raise ValueError("a coordinate must contain exactly two values")
    result = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(f"coordinate {value} is outside {INPUT_MIN}-{INPUT_MAX}")
        clamped = min(value, MAP_SIZE)
        result.append((clamped // CELL_SIZE) * CELL_SIZE)
    return result[0], result[1]


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant position (grid origin).
        cus_pos: Customer position (grid origin).
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider or None.
        created_tick: Tick at which the order was created.
        completed_tick: Tick at which the order was delivered or None.
        distance: Manhattan distance from restaurant to customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        self.id: int = next(_order_ids)
        self.res_pos: Point = to_grid_origin(res_pos)
        self.cus_pos: Point = to_grid_origin(cus_pos)
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.created_tick: int = int(globalvar.get_value("tick", 0))
        self.completed_tick: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        order list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = "completed"
        self.completed_tick = int(tick)

    def time_taken(self) -> Optional[int]:
        """Return the number of ticks from creation to completion.

        Returns:
            Ticks taken, or None if the order is not completed.
        """
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency as distance units per tick.

        Returns:
            Efficiency value, or None if it cannot be computed.
        """
        taken = self.time_taken()
        if not taken:
            return None
        return self.distance / taken

    def to_list(self) -> list:
        """Return the order in ``[restaurant_x, restaurant_y, customer_x, customer_y]`` form."""
        return [self.res_pos[0], self.res_pos[1], self.cus_pos[0], self.cus_pos[1]]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
        }
