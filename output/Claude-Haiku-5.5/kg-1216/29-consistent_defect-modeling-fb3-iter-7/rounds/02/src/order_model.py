"""Order data model with coordinate conversion and lifecycle handling."""

import logging

import globalvar
from path_planner import GridMap

logger = logging.getLogger(__name__)

GRID = GridMap()

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _parse_pos(pos):
    """Parse a coordinate pair into two integers.

    Args:
        pos: Sequence of two values, e.g. ``(x, y)`` or ``[x, y]``.

    Returns:
        Tuple (x, y) of ints.

    Raises:
        ValueError: If the input is not a pair of integer-like values.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError("position must be a pair of coordinates")
    try:
        return int(x), int(y)
    except (TypeError, ValueError):
        raise ValueError("coordinates must be integers")


def to_grid_point(value):
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Points at integer hundreds (e.g. 100, 200) are kept unchanged, so they
    lie on the street grid. Values are clamped to the 0-800 map range.

    Args:
        value: Raw coordinate.

    Returns:
        Integer coordinate on the grid, in the range 0-800.
    """
    clamped = min(max(int(value), 0), GRID.map_size)
    return (clamped // GRID.cell_size) * GRID.cell_size


def _next_order_id():
    """Return a unique, auto-incrementing order identifier."""
    counter = globalvar.get_value("order_id_counter", 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Original restaurant input coordinates.
        raw_customer: Original customer input coordinates.
        restaurant_x, restaurant_y: Restaurant grid point (top-left corner).
        customer_x, customer_y: Customer grid point (top-left corner).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Simulation tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant coordinates in the 0-800 range.
            cus_pos: (x, y) customer coordinates in the 0-800 range.

        Raises:
            ValueError: If either position is malformed.
        """
        rx, ry = _parse_pos(res_pos)
        cx, cy = _parse_pos(cus_pos)
        self.id = _next_order_id()
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.restaurant_x = to_grid_point(rx)
        self.restaurant_y = to_grid_point(ry)
        self.customer_x = to_grid_point(cx)
        self.customer_y = to_grid_point(cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("current_time", 0)
        self.completion_time = None
        self.distance = float(
            abs(self.customer_x - self.restaurant_x)
            + abs(self.customer_y - self.restaurant_y)
        )
        self.time_taken = None
        logger.debug("Order %s created", self.id)

    @property
    def order_id(self):
        """Alias of ``id`` matching the domain model naming."""
        return self.id

    @property
    def restaurant_pos(self):
        """Restaurant grid point as an (x, y) tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Customer grid point as an (x, y) tuple."""
        return (self.customer_x, self.customer_y)

    def is_active(self):
        """Return True if the order has not been completed yet."""
        return self.status != STATUS_COMPLETED

    def assign_to(self, rider_id):
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def set_status(self, status):
        """Set the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, time):
        """Mark the order as delivered and record completion metrics.

        Args:
            time: Simulation tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = time
        self.time_taken = time - self.start_time
        logger.info("Order %s completed at tick %s", self.id, time)

    def __repr__(self):
        return "Order(id=%s, status=%s, rider_id=%s)" % (
            self.id,
            self.status,
            self.rider_id,
        )
