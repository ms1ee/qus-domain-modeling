"""Order data model: coordinate validation, snapping and lifecycle."""

import itertools
import logging

from globalvar import get_value
from path_planner import MAP_SIZE, manhattan, snap_to_cell

LOGGER = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _parse_position(pos, label):
    """Validate an ``(x, y)`` pair and snap it to its grid cell corner.

    Input coordinates are converted to the top-left corner of the grid cell
    that contains them, so points at integer hundreds are kept unchanged.

    Args:
        pos: Sequence of two integers in range 0-800.
        label: Name used in error messages.

    Returns:
        Snapped tuple ``(grid_x, grid_y)``.

    Raises:
        ValueError: If the input is malformed or out of range.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be two coordinates")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} out of range 0-{MAP_SIZE}")
    return snap_to_cell(x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Snapped pickup coordinates.
        customer_x, customer_y: Snapped delivery coordinates.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos: ``(x, y)`` restaurant location (0-800).
            cus_pos: ``(x, y)`` customer location (0-800).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.id = next(Order._id_sequence)
        self.restaurant_x, self.restaurant_y = _parse_position(res_pos, "Restaurant")
        self.customer_x, self.customer_y = _parse_position(cus_pos, "Customer")
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = get_value("current_tick", 0) or 0
        self.completion_time = None
        self.distance = manhattan(self.restaurant_pos, self.customer_pos)
        LOGGER.info("Order %d created", self.id)

    @property
    def restaurant_pos(self):
        """Return the restaurant grid corner as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self):
        """Return the customer grid corner as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered at the given tick.

        Args:
            tick: Simulated time of completion.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        LOGGER.info("Order %d completed at tick %s", self.id, tick)

    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def efficiency(self):
        """Return delivery efficiency (distance per tick), or None."""
        taken = self.time_taken()
        if not taken:
            return None
        return self.distance / taken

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
            "time_taken": self.time_taken(),
            "efficiency": self.efficiency(),
        }
