"""Order data model with coordinate conversion and lifecycle tracking."""

from typing import Any, Dict, Tuple

import globalvar
from path_planner import MAP_SIZE, Point, to_cell_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _validate_point(point: Any, name: str) -> Point:
    """Validate a raw coordinate pair.

    Args:
        point: Sequence of two integers in the range 0-800.
        name: Label used in error messages.

    Returns:
        The validated (x, y) tuple.

    Raises:
        ValueError: If the point is malformed, non-integer, or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{name} must contain exactly two coordinates")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{name} coordinate {value} is out of range 0-{MAP_SIZE}")
    return (x, y)


def _next_order_id() -> int:
    """Issue the next unique order id from the global counter.

    Returns:
        A new positive integer id.
    """
    value = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", value)
    return value


class Order:
    """A food delivery order from a restaurant to a customer.

    Coordinates are given in the 0-800 range and converted to the center of
    their grid cell.

    Attributes:
        id: Unique order id.
        restaurant_x / restaurant_y: Restaurant cell-center coordinates.
        customer_x / customer_y: Customer cell-center coordinates.
        start_time: Tick when the order was created.
        completion_time: Tick when delivery finished, or None.
        distance: Units travelled by the assigned rider for this order.
        time_taken: Ticks from creation to completion, or None.
        status: created, assigned, picking_up, delivering or completed.
        rider_id: Id of the assigned rider, or None.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant location, integers 0-800.
            cus_pos: (x, y) customer location, integers 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        rx, ry = _validate_point(res_pos, "Restaurant")
        cx, cy = _validate_point(cus_pos, "Customer")
        self.id = _next_order_id()
        self.restaurant_x, self.restaurant_y = to_cell_center((rx, ry))
        self.customer_x, self.customer_y = to_cell_center((cx, cy))
        self.start_time = int(globalvar.get_value("current_tick", 0))
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.status = STATUS_CREATED
        self.rider_id = None

    @property
    def restaurant_pos(self) -> Point:
        """Restaurant cell-center as an (x, y) tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Point:
        """Customer cell-center as an (x, y) tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def coordinates(self) -> Tuple[int, int, int, int]:
        """Cell-center coordinates as [restaurant_x, restaurant_y, customer_x, customer_y]."""
        return (self.restaurant_x, self.restaurant_y, self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Id of the rider taking the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Tick at which delivery happened.
        """
        self.completion_time = int(tick)
        self.time_taken = int(tick) - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order for persistence.

        Returns:
            Dictionary with all order attributes.
        """
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }
