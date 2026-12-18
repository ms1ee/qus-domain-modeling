"""Order data model."""

from typing import Any, Dict, Optional, Tuple

import globalvar
from path_planner import grid_center, manhattan, validate_point


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Raw restaurant coordinates (0-800).
        customer_x, customer_y: Raw customer coordinates (0-800).
        res_center, cus_center: Grid cell center points used for routing.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        assigned_rider_id: Rider handling the order, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery completed, or None.
        distance: Manhattan distance between the grid centers of the
            restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
    """

    _id_counter = 0

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create a pending order.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` with integers in 0-800.
            cus_pos: ``[customer_x, customer_y]`` with integers in 0-800.

        Raises:
            ValueError: If a coordinate is out of range or malformed.
            TypeError: If a coordinate is not an integer.
        """
        restaurant = validate_point(res_pos)
        customer = validate_point(cus_pos)
        Order._id_counter += 1
        self.id = Order._id_counter
        self.restaurant_x, self.restaurant_y = restaurant
        self.customer_x, self.customer_y = customer
        self.res_center: Tuple[int, int] = (
            grid_center(self.restaurant_x),
            grid_center(self.restaurant_y),
        )
        self.cus_center: Tuple[int, int] = (
            grid_center(self.customer_x),
            grid_center(self.customer_y),
        )
        self.status = "pending"
        self.assigned_rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance = manhattan(self.res_center, self.cus_center)
        self.time_taken: Optional[int] = None

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Raw restaurant coordinates."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer(self) -> Tuple[int, int]:
        """Raw customer coordinates."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to the rider ``rider_id``."""
        self.assigned_rider_id = int(rider_id)
        self.status = "assigned"

    def mark_picking_up(self) -> None:
        """Mark the order as being collected from the restaurant."""
        self.status = "picking_up"

    def mark_delivering(self) -> None:
        """Mark the order as on its way to the customer."""
        self.status = "delivering"

    def complete(self, completion_time: int) -> None:
        """Mark the order completed and record efficiency data."""
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "assigned_rider_id": self.assigned_rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
