"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with coordinates in the range 0-800. Coordinates are snapped
to the centres of their grid cells on creation.
"""

import itertools
import logging

import globalvar
from grid import Grid

logger = logging.getLogger(__name__)

_order_ids = itertools.count(1)


def _parse_position(pos, label):
    """Validate and snap a raw ``(x, y)`` pair to cell centres.

    Args:
        pos: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        Tuple ``(center_x, center_y)``.

    Raises:
        ValueError: If the sequence is malformed or out of range.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be a pair of coordinates") from None
    x = Grid.validate_coordinate(x)
    y = Grid.validate_coordinate(y)
    return Grid.to_center_point(x, y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        status: One of pending, assigned, picking_up, delivering, completed.
        restaurant_x: Restaurant cell-centre X coordinate.
        restaurant_y: Restaurant cell-centre Y coordinate.
        customer_x: Customer cell-centre X coordinate.
        customer_y: Customer cell-centre Y coordinate.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was assigned.
        completion_time: Tick at which delivery finished, or None.
        distance: Distance travelled by the rider for this order.
        time_taken: Ticks from assignment to completion, or None.
        path_points: Positions visited by the rider, used for route maps.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in 0-800.
            cus_pos: ``(customer_x, customer_y)`` in 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        rest_x, rest_y = _parse_position(res_pos, "restaurant")
        cust_x, cust_y = _parse_position(cus_pos, "customer")
        self.id = next(_order_ids)
        self.restaurant_x = rest_x
        self.restaurant_y = rest_y
        self.customer_x = cust_x
        self.customer_y = cust_y
        self.status = Order.PENDING
        self.rider_id = None
        self.start_time = None
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.path_points = []

    @property
    def restaurant_pos(self):
        """Return the restaurant cell-centre as ``(x, y)``."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the customer cell-centre as ``(x, y)``."""
        return (self.customer_x, self.customer_y)

    @property
    def is_completed(self):
        """Return True once the order has been delivered."""
        return self.status == Order.COMPLETED

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = Order.ASSIGNED
        self.start_time = globalvar.get_value("simulated_time", 0)
        logger.info("Order #%d assigned to rider R%d", self.id, rider_id)

    def set_status(self, status):
        """Update the lifecycle status.

        Args:
            status: New status string.
        """
        self.status = status

    def mark_completed(self, time):
        """Record delivery completion and derived efficiency data.

        Args:
            time: Tick at which the delivery was completed.
        """
        self.completion_time = time
        start = self.start_time if self.start_time is not None else time
        self.time_taken = time - start
        self.status = Order.COMPLETED
        logger.info(
            "Order #%d completed at tick %d (%d ticks, %.1f units)",
            self.id, time, self.time_taken, self.distance,
        )

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
