"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with coordinates in the range 0-800. Coordinates are kept as
entered and additionally converted to grid cell centres for routing.
"""

from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import grid_center, validate_coordinate

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _next_order_id() -> int:
    """Return the next unique order identifier from the global store."""
    counter = int(globalvar.get_value("order_counter") or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A food delivery order with pickup and drop-off locations."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``.
            cus_pos: ``(customer_x, customer_y)``.

        Raises:
            ValueError: If the structure or any coordinate is invalid.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("an order needs exactly four coordinates")
        rx, ry = [validate_coordinate(v) for v in res_pos]
        cx, cy = [validate_coordinate(v) for v in cus_pos]

        self.id = _next_order_id()
        self.restaurant_x = rx
        self.restaurant_y = ry
        self.customer_x = cx
        self.customer_y = cy
        self.res_center: Tuple[int, int] = grid_center(rx, ry)
        self.cus_center: Tuple[int, int] = grid_center(cx, cy)
        self.start_time = int(globalvar.get_value("current_tick") or 0)
        self.distance = 0
        self.time_taken = None
        self.completion_time = None
        self.rider_id = None
        self.status = STATUS_CREATED

    @property
    def order_id(self) -> int:
        """Alias of :attr:`id`."""
        return self.id

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that was assigned to this order.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def add_distance(self, amount: int) -> None:
        """Add travelled distance to this order's total."""
        self.distance += amount

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and compute efficiency metrics.

        Args:
            completion_time: Tick at which the delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "rider_id": self.rider_id,
            "status": self.status,
        }
