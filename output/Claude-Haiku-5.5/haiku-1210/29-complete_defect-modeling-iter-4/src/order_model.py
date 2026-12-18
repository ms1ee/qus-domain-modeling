"""Order data model.

An order stores the raw restaurant and customer coordinates entered by the
user and their grid cell centres. Its lifecycle is pending -> assigned ->
picking_up -> delivering -> completed.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import current_tick
from grid_map import to_grid_point, validate_point
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        status: Lifecycle status string; "completed" after delivery.
        res_pos: Restaurant grid cell centre ``(x, y)``.
        cus_pos: Customer grid cell centre ``(x, y)``.
        restaurant_x, restaurant_y, customer_x, customer_y: Grid centres.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Route length from restaurant to customer in units.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range.
        """
        restaurant_raw = validate_point(res_pos)
        customer_raw = validate_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.restaurant_input = restaurant_raw
        self.customer_input = customer_raw
        self.res_pos: Tuple[int, int] = to_grid_point(*restaurant_raw)
        self.cus_pos: Tuple[int, int] = to_grid_point(*customer_raw)
        self.restaurant_x, self.restaurant_y = self.res_pos
        self.customer_x, self.customer_y = self.cus_pos
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = current_tick()
        self.completion_time: Optional[int] = None
        self.distance = PathPlanner().plan(self.res_pos, self.cus_pos).total_distance
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider.

        The caller is responsible for appending this order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider taking the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and compute efficiency data.

        Args:
            completion_time: Tick at which delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable description of the order.

        Returns:
            Dictionary with all order attributes.
        """
        return {
            "id": self.id,
            "status": self.status,
            "restaurant_x": self.restaurant_x,
            "restaurant_y": self.restaurant_y,
            "customer_x": self.customer_x,
            "customer_y": self.customer_y,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
