"""Order data model.

An Order records the raw restaurant and customer coordinates supplied by the
user, converts them to grid cell centres, and tracks the order lifecycle:
pending -> assigned -> picking up -> delivering -> completed.
"""

import logging
from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import to_grid_center, validate_coordinate

logger = logging.getLogger(__name__)


def _parse_point(point: Sequence[Any], name: str) -> Tuple[int, int]:
    """Validate a two-element (x, y) sequence of integers in range 0-800."""
    if len(point) != 2:
        raise ValueError(f"{name} location must contain exactly 2 values (x, y)")
    x = validate_coordinate(point[0], f"{name} x")
    y = validate_coordinate(point[1], f"{name} y")
    return x, y


def _next_order_id() -> int:
    """Return the next unique order ID and store the counter globally."""
    order_id = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", order_id)
    return order_id


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Raw restaurant coordinates entered by the user.
        cus_pos: Raw customer coordinates entered by the user.
        restaurant_x, restaurant_y: Restaurant grid cell centre.
        customer_x, customer_y: Customer grid cell centre.
        status: "pending", "assigned", "picking up", "delivering" or "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Total distance travelled by the rider for this order.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [restaurant_x, restaurant_y], each within 0-800.
            cus_pos: [customer_x, customer_y], each within 0-800.

        Raises:
            ValueError: If a coordinate is missing, non-integer or out of range.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.res_pos = (rx, ry)
        self.cus_pos = (cx, cy)
        self.restaurant_x = to_grid_center(rx)
        self.restaurant_y = to_grid_center(ry)
        self.customer_x = to_grid_center(cx)
        self.customer_y = to_grid_center(cy)
        self.status = "pending"
        self.rider_id = None
        self.start_time = int(globalvar.get_value("current_tick", 0))
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        logger.info("Order %d created: restaurant %s, customer %s",
                    self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to the given rider."""
        self.rider_id = int(rider_id)
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at ``tick`` and compute its duration."""
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        self.status = "completed"
        logger.info("Order %d completed at tick %d (%d ticks)",
                    self.id, tick, self.time_taken)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant_input": list(self.res_pos),
            "customer_input": list(self.cus_pos),
            "restaurant_x": self.restaurant_x,
            "restaurant_y": self.restaurant_y,
            "customer_x": self.customer_x,
            "customer_y": self.customer_y,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
