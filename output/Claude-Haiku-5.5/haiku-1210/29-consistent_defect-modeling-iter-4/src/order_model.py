"""Order data model with coordinate normalisation."""

from typing import Optional, Sequence, Tuple

import globalvar

GRID_CELL = 100
MAP_SIZE = 800
ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering", "completed")


def snap_to_cell(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        The multiple of 100 at or below ``value``.
    """
    return (int(value) // GRID_CELL) * GRID_CELL


def validate_point(point: Sequence[int]) -> Tuple[int, int]:
    """Validate a raw (x, y) location.

    Args:
        point: Sequence with two integer coordinates in 0-800.

    Returns:
        The validated (x, y) tuple.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError("A location must have exactly two coordinates.")
    x, y = point
    for value in (x, y):
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"Coordinate {value!r} is not an integer.")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"Coordinate {value} is outside the allowed range 0-{MAP_SIZE}."
            )
    return int(x), int(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant cell corner.
        customer_x, customer_y: Customer cell corner.
        restaurant_pos, customer_pos: (x, y) tuples of the corners.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
        status: One of ORDER_STATUSES; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw coordinates.

        Args:
            res_pos: Restaurant location (x, y) in 0-800.
            cus_pos: Customer location (x, y) in 0-800.

        Raises:
            ValueError: If either location is invalid.
        """
        rx, ry = validate_point(res_pos)
        cx, cy = validate_point(cus_pos)

        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter

        self.restaurant_x = snap_to_cell(rx)
        self.restaurant_y = snap_to_cell(ry)
        self.customer_x = snap_to_cell(cx)
        self.customer_y = snap_to_cell(cy)
        self.restaurant_pos = (self.restaurant_x, self.restaurant_y)
        self.customer_pos = (self.customer_x, self.customer_y)

        self.start_time = int(globalvar.get_value("tick", 0))
        self.completion_time: Optional[int] = None
        self.distance = float(
            abs(self.restaurant_x - self.customer_x)
            + abs(self.restaurant_y - self.customer_y)
        )
        self.status = "pending"
        self.rider_id: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at the given tick.

        Args:
            tick: Simulation tick of completion.
        """
        self.status = "completed"
        self.completion_time = tick

    def time_taken(self) -> Optional[int]:
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency (distance units per tick), or None."""
        taken = self.time_taken()
        if not taken:
            return None
        return self.distance / taken
