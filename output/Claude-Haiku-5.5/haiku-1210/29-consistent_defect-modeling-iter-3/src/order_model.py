"""Order data model.

An ``Order`` stores restaurant and customer locations converted to grid
cell corners, its lifecycle status, and delivery timing data.
"""

import itertools
import logging

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ID_SEQUENCE = itertools.count(1)
_planner = PathPlanner()


def _validate_point(point):
    """Validate an ``(x, y)`` pair of integers and return it as a tuple.

    Raises:
        ValueError: If the point is malformed or not integer typed.
    """
    if not isinstance(point, (tuple, list)) or len(point) != 2:
        raise ValueError(f"Point must be a pair (x, y), got {point!r}")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinates must be integers, got {value!r}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique, auto-incremented order identifier.
        restaurant_x, restaurant_y (int): Snapped restaurant grid point.
        customer_x, customer_y (int): Snapped customer grid point.
        start_time (int): Simulation tick when the order was created.
        pickup_time (int | None): Tick when the rider reached the restaurant.
        completion_time (int | None): Tick when the order was delivered.
        distance (int): Manhattan distance between restaurant and customer.
        status (str): One of pending, assigned, delivering, completed.
        rider_id (int | None): Identifier of the assigned rider.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant location, integers in 0-1000.
            cus_pos: (x, y) customer location, integers in 0-1000.

        Raises:
            ValueError: If coordinates are malformed or not integers.
        """
        rx, ry = _validate_point(res_pos)
        cx, cy = _validate_point(cus_pos)
        self.id = next(_ID_SEQUENCE)
        self.restaurant_x = _planner.snap_to_cell(rx)
        self.restaurant_y = _planner.snap_to_cell(ry)
        self.customer_x = _planner.snap_to_cell(cx)
        self.customer_y = _planner.snap_to_cell(cy)
        self.start_time = get_value("current_time", 0)
        self.pickup_time = None
        self.completion_time = None
        self.distance = (
            abs(self.restaurant_x - self.customer_x)
            + abs(self.restaurant_y - self.customer_y)
        )
        self.status = STATUS_PENDING
        self.rider_id = None
        logger.info("Order %d created", self.id)

    @property
    def restaurant_pos(self):
        """Return the restaurant grid point as an (x, y) tuple."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self):
        """Return the customer grid point as an (x, y) tuple."""
        return self.customer_x, self.customer_y

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self):
        """Delivery distance per tick, or None if not completed."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_arrived_at_merchant(self, time):
        """Record pickup at the restaurant and switch to delivering."""
        self.pickup_time = time
        self.status = STATUS_DELIVERING

    def mark_completed(self, time):
        """Record delivery completion at tick ``time``."""
        self.completion_time = time
        self.status = STATUS_COMPLETED
        logger.info("Order %d completed at tick %d", self.id, time)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "distance": self.distance,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "status": self.status,
            "rider_id": self.rider_id,
        }
