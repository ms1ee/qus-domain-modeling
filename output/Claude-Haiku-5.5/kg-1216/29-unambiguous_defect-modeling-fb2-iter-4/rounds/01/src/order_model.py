"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with coordinates in 0..800. Coordinates are snapped to the nearest
intersection on the street grid when the order is created.
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number (1-based, increasing).
        restaurant_x, restaurant_y: Snapped restaurant location.
        customer_x, customer_y: Snapped customer location.
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Manhattan delivery distance between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
    """

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) of the restaurant.
            cus_pos: (x, y) of the customer.
        """
        Order._id_counter += 1
        self.id = Order._id_counter
        self.restaurant_x = PathPlanner.snap_to_node(res_pos[0])
        self.restaurant_y = PathPlanner.snap_to_node(res_pos[1])
        self.customer_x = PathPlanner.snap_to_node(cus_pos[0])
        self.customer_y = PathPlanner.snap_to_node(cus_pos[1])
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_tick") or 0)
        self.completion_time: Optional[int] = None
        self.distance = PathPlanner.manhattan(self.restaurant_pos, self.customer_pos)
        self.time_taken: Optional[int] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant grid position as (x, y)."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer grid position as (x, y)."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def update_status(self, status: str) -> None:
        """Set the order's lifecycle status."""
        self.status = status

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Tick at which delivery was completed.
        """
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a dictionary."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
