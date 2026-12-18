"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with each coordinate in the range 0-800. Pickup and delivery locations are
converted to grid cell centre points for routing.
"""

import logging

import globalvar
from path_planner import to_cell_center

logger = logging.getLogger("dispatch.order")

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _validate_point(point, name):
    """Validate an (x, y) integer pair against the configured map range.

    Args:
        point: Sequence of two integers.
        name: Label used in error messages.

    Returns:
        Tuple (x, y) of ints.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} location must be a pair of integers")
    cfg = globalvar.get_value("config")
    low = int(cfg["coord_min"])
    high = int(cfg["map_size"])
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} coordinates must be integers")
        if not low <= value <= high:
            raise ValueError(
                f"{name} coordinate {value} is outside the range {low}-{high}"
            )
        values.append(value)
    return values[0], values[1]


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create a new order and assign it a unique identifier.

        Args:
            res_pos: [restaurant_x, restaurant_y] integers (0-800).
            cus_pos: [customer_x, customer_y] integers (0-800).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        rx, ry = _validate_point(res_pos, "restaurant")
        cx, cy = _validate_point(cus_pos, "customer")
        order_number = int(globalvar.get_value("order_id_counter", 0)) + 1
        globalvar.set_value("order_id_counter", order_number)

        self.id = order_number
        self.restaurant_x = rx
        self.restaurant_y = ry
        self.customer_x = cx
        self.customer_y = cy
        self.restaurant_cell = to_cell_center(rx, ry)
        self.customer_cell = to_cell_center(cx, cy)
        self.status = STATUS_CREATED
        self.start_time = int(globalvar.get_value("tick", 0))
        self.completion_time = None
        self.distance = 0
        self.time_taken = None
        self.rider_id = None
        logger.info("Order #%d created", self.id)

    def assign_to(self, rider_id):
        """Record the rider this order has been assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as completed and compute its efficiency data.

        Args:
            tick: Simulated time at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        logger.info(
            "Order #%d completed at tick %d (taken %d, distance %d)",
            self.id, self.completion_time, self.time_taken, self.distance,
        )

    @property
    def is_active(self):
        """Return True while the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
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
