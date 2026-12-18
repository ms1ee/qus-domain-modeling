"""Order data model: coordinate validation, lifecycle and statistics."""

from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value, set_value
from grid_map import GridMap

Point = Tuple[int, int]

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_GRID = GridMap()


def _validate_point(point: Sequence[int], label: str) -> Point:
    """Validate a raw (x, y) pair as integers within 0-800.

    Args:
        point: Two-element sequence of coordinates.
        label: Name used in error messages (e.g. "Restaurant").

    Returns:
        The validated (x, y) tuple.

    Raises:
        ValueError: If the structure, type or range is invalid.
    """
    if len(point) != 2:
        raise ValueError(f"{label} location must contain exactly 2 coordinates.")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinate {value!r} is not an integer.")
        if not _GRID.is_valid_coordinate(value):
            raise ValueError(f"{label} coordinate {value} is outside the 0-800 range.")
        values.append(value)
    return (values[0], values[1])


def _next_order_id() -> int:
    """Allocate the next unique order identifier."""
    new_id = int(get_value("order_id_counter", 0)) + 1
    set_value("order_id_counter", new_id)
    return new_id


class Order:
    """A food delivery order from a restaurant to a customer.

    Coordinates are converted to cell centers for display, while the pickup
    and delivery nodes are the street intersections used for routing.

    Attributes:
        id: Unique order identifier.
        status: One of pending, assigned, picking_up, delivering, completed.
        restaurant_x, restaurant_y: Restaurant cell-center coordinates.
        customer_x, customer_y: Customer cell-center coordinates.
        pickup_node: Street intersection used to reach the restaurant.
        delivery_node: Street intersection used to reach the customer.
        rider_id: Identifier of the assigned rider, if any.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick when delivery finished.
        distance: Units travelled by the rider for this order.
        time_taken: Ticks between start and completion.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant (x, y) in the 0-800 range.
            cus_pos: Customer (x, y) in the 0-800 range.

        Raises:
            ValueError: If either location is malformed or out of range.
        """
        rx, ry = _validate_point(res_pos, "Restaurant")
        cx, cy = _validate_point(cus_pos, "Customer")
        self.id = _next_order_id()
        self.restaurant_x = _GRID.cell_center(rx)
        self.restaurant_y = _GRID.cell_center(ry)
        self.customer_x = _GRID.cell_center(cx)
        self.customer_y = _GRID.cell_center(cy)
        self.pickup_node: Point = _GRID.access_point(rx, ry)
        self.delivery_node: Point = _GRID.access_point(cx, cy)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(get_value("simulated_time", 0))
        self.completion_time: Optional[int] = None
        self.distance = 0
        self.time_taken: Optional[int] = None

    @property
    def is_active(self) -> bool:
        """Return True while the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider taking the order.
        """
        self.rider_id = int(rider_id)
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def set_status(self, status: str) -> None:
        """Update the lifecycle status of the order."""
        self.status = status

    def complete(self, completion_time: int, distance: int) -> None:
        """Mark the order as delivered and record efficiency statistics.

        Args:
            completion_time: Simulated tick of delivery.
            distance: Units travelled by the rider for this order.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(completion_time)
        self.distance = int(distance)
        self.time_taken = self.completion_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order for persistence."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
        }
