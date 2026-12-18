"""Order data model: coordinates, lifecycle status and delivery metrics."""

import logging
from typing import Any, Dict, Optional, Sequence

from globalvar import get_value, set_value
from path_planner import PathPlanner, Point, to_grid_center, validate_coordinate

logger = logging.getLogger(__name__)

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

_planner = PathPlanner()


def _next_order_id() -> int:
    """Return a new unique order identifier (starting at 1)."""
    counter = int(get_value("order_counter", 0) or 0) + 1
    set_value("order_counter", counter)
    return counter


def _parse_position(position: Sequence[int], label: str) -> Point:
    """Validate a raw ``(x, y)`` input position."""
    if len(position) != 2:
        raise ValueError(f"{label} position must contain exactly two coordinates")
    x = validate_coordinate(position[0], f"{label} x")
    y = validate_coordinate(position[1], f"{label} y")
    return x, y


class Order:
    """A food delivery order.

    The restaurant and customer raw coordinates (0-800) are converted to the
    center points of their grid cells.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant cell-center coordinates.
        customer_x, customer_y: Customer cell-center coordinates.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Route length from restaurant to customer in map units.
        time_taken: Ticks between creation and delivery, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location (0-800).
            cus_pos: ``(x, y)`` customer location (0-800).

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        raw_res = _parse_position(res_pos, "restaurant")
        raw_cus = _parse_position(cus_pos, "customer")
        self.id = _next_order_id()
        self.restaurant_x, self.restaurant_y = to_grid_center(*raw_res)
        self.customer_x, self.customer_y = to_grid_center(*raw_cus)
        self.status = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance = _planner.plan(self.restaurant, self.customer).total_distance
        self.time_taken: Optional[int] = None
        logger.info("Order #%d created: restaurant=%s customer=%s", self.id, self.restaurant, self.customer)

    @property
    def restaurant(self) -> Point:
        """Restaurant cell-center coordinates as a tuple."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Point:
        """Customer cell-center coordinates as a tuple."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that serves this order.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute delivery metrics.

        Args:
            tick: The simulated tick at which delivery happened.

        Raises:
            RuntimeError: If the order has already been completed.
        """
        if self.status == ORDER_COMPLETED:
            raise RuntimeError(f"order #{self.id} is already completed")
        self.status = ORDER_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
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
