"""Order data model.

An order carries the restaurant (pickup) and customer (drop-off) locations,
converted to grid cell centres, together with lifecycle timestamps and
delivery metrics.
"""

import itertools

from globalvar import get_value
from grid import manhattan, to_cell_center, validate_coordinate

_order_ids = itertools.count(1)


def _parse_point(pos, label):
    """Validate and return an ``(x, y)`` tuple from ``pos``.

    Args:
        pos: Sequence of two integers.
        label: Human readable name used in error messages.

    Raises:
        ValueError: If ``pos`` does not contain exactly two coordinates.
    """
    if len(pos) != 2:
        raise ValueError(f"{label} location must be (x, y)")
    return validate_coordinate(pos[0]), validate_coordinate(pos[1])


class Order:
    """A single food delivery order."""

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create an order.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in map units (0-800).
            cus_pos: ``(customer_x, customer_y)`` in map units (0-800).

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range.
        """
        rx, ry = _parse_point(res_pos, "Restaurant")
        cx, cy = _parse_point(cus_pos, "Customer")
        self.id = next(_order_ids)
        self.input_restaurant = (rx, ry)
        self.input_customer = (cx, cy)
        self.restaurant_x = to_cell_center(rx)
        self.restaurant_y = to_cell_center(ry)
        self.customer_x = to_cell_center(cx)
        self.customer_y = to_cell_center(cy)
        self.status = self.PENDING
        self.rider_id = None
        self.start_time = get_value("current_time", 0)
        self.completion_time = None
        self.distance = manhattan(self.restaurant_pos, self.customer_pos)
        self.time_taken = None
        self.settled = False

    @property
    def restaurant_pos(self):
        """Return the restaurant cell centre as ``(x, y)``."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the customer cell centre as ``(x, y)``."""
        return (self.customer_x, self.customer_y)

    def as_list(self):
        """Return the raw input format ``[rx, ry, cx, cy]``."""
        return [*self.input_restaurant, *self.input_customer]

    def assign_to(self, rider_id):
        """Record that the order was assigned to the rider ``rider_id``."""
        self.rider_id = rider_id
        self.status = self.ASSIGNED

    def complete(self, time):
        """Mark the order as delivered at simulated time ``time``.

        Records completion time and the total time taken since creation.
        """
        self.status = self.COMPLETED
        self.completion_time = time
        self.time_taken = time - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "input": self.as_list(),
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
