"""Order data model.

An order is created from a restaurant position and a customer position in map
units (0-800). Both positions are converted to grid cell centres.
"""

import logging

from globalvar import get_value, next_id
from path_planner import manhattan, to_cell_center_point, validate_coordinate

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _current_tick():
    """Return the current simulated tick from the global store."""
    return int(get_value("current_tick", 0) or 0)


def _parse_position(pos, label):
    """Validate an (x, y) position.

    Args:
        pos (sequence): Two integer coordinates.
        label (str): Name used in error messages.

    Returns:
        tuple[int, int]: Validated (x, y).

    Raises:
        ValueError: If the position is malformed or out of range.
    """
    try:
        items = list(pos)
    except TypeError as exc:
        raise ValueError(f"{label} position must be a pair of coordinates") from exc
    if len(items) != 2:
        raise ValueError(f"{label} position must have exactly 2 coordinates")
    x = validate_coordinate(items[0], f"{label} x")
    y = validate_coordinate(items[1], f"{label} y")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order.

        Args:
            res_pos (sequence[int]): Restaurant ``(x, y)`` in range 0-800.
            cus_pos (sequence[int]): Customer ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        res_x, res_y = _parse_position(res_pos, "restaurant")
        cus_x, cus_y = _parse_position(cus_pos, "customer")

        self.id = next_id("order_id_counter")
        self.input_restaurant = (res_x, res_y)
        self.input_customer = (cus_x, cus_y)
        self.restaurant_x, self.restaurant_y = to_cell_center_point(res_x, res_y)
        self.customer_x, self.customer_y = to_cell_center_point(cus_x, cus_y)
        self.start_time = _current_tick()
        self.completion_time = None
        self.rider_id = None
        self.status = STATUS_PENDING
        self.distance = float(manhattan(
            (self.restaurant_x, self.restaurant_y),
            (self.customer_x, self.customer_y)))

    def assign_to(self, rider_id):
        """Record the rider the order is assigned to.

        Args:
            rider_id (int): ID of the assigned rider.

        Returns:
            None
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick=None):
        """Mark the order as delivered and record the completion time.

        Args:
            tick (int | None): Completion tick. Defaults to the current tick.

        Returns:
            None
        """
        self.completion_time = _current_tick() if tick is None else tick
        self.status = STATUS_COMPLETED
        logger.info("Order %s completed at tick %s", self.id, self.completion_time)

    @property
    def time_taken(self):
        """Return the number of ticks from creation to completion, or None."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            dict: Order fields and delivery efficiency data.
        """
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }
