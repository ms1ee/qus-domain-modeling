"""Order data model.

An order is described by the restaurant and customer coordinates entered by
the user, ``[restaurant_x, restaurant_y, customer_x, customer_y]``, each in the
range 0-800. The coordinates are also converted to grid cell centres.
"""

import itertools
from typing import Any, Dict, Optional, Sequence

from grid_map import Point, to_center, validate_point

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_ACCEPTED = "accepted"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant coordinates as entered (0-800).
        customer_x, customer_y: Customer coordinates as entered (0-800).
        restaurant_center: Grid cell centre of the restaurant.
        customer_center: Grid cell centre of the customer.
        status: Lifecycle status string; "completed" after delivery.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Route length from restaurant to customer, in units.
        time_taken: Ticks between creation and delivery, or None.
        settled: True once the order's payment has been processed.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: int = 0) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``(x, y)`` of the restaurant, each 0-800.
            cus_pos: ``(x, y)`` of the customer, each 0-800.
            start_time: Tick at which the order is created.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        self.id = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = validate_point(res_pos)
        self.customer_x, self.customer_y = validate_point(cus_pos)
        self.restaurant_center: Point = to_center(self.restaurant_x,
                                                  self.restaurant_y)
        self.customer_center: Point = to_center(self.customer_x,
                                                self.customer_y)
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_time = int(start_time)
        self.completion_time: Optional[int] = None
        self.distance = 0
        self.time_taken: Optional[int] = None
        self.settled = False

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at ``tick`` and compute timings."""
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = max(0, self.completion_time - self.start_time)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: distance covered per tick taken."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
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

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status}, "
                f"rider={self.rider_id})")
