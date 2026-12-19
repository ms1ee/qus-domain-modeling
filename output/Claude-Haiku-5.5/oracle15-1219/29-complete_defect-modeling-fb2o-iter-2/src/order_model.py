"""Order data model for the food delivery dispatch simulator."""

import itertools
import logging

from config import MAP_SIZE
from path_planner import GridMap

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def validate_coordinates(values):
    """Validate the four order coordinates.

    Args:
        values (sequence): ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        list[int]: The validated coordinates.

    Raises:
        ValueError: If the length is wrong, a value is not an integer, or a
            value is outside ``0-800``.
    """
    if values is None or len(values) != 4:
        raise ValueError(
            "expected exactly 4 coordinates: restaurant_x restaurant_y "
            "customer_x customer_y")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
        result.append(value)
    return result


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique, auto-incremented order identifier.
        restaurant_x, restaurant_y (int): Raw restaurant coordinates.
        customer_x, customer_y (int): Raw customer coordinates.
        res_pos (tuple[int, int]): Restaurant grid-cell centre.
        cus_pos (tuple[int, int]): Customer grid-cell centre.
        status (str): One of the ``STATUS_*`` constants.
        rider_id (int | None): Assigned rider.
        start_time (int): Simulated time when the order was created.
        distance (int): Planned route length in units.
        time_taken (int | None): Ticks from creation to delivery.
        completion_time (int | None): Simulated time of delivery.
        efficiency (float): Distance covered per tick after completion.
    """

    def __init__(self, res_pos, cus_pos, grid=None):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos (sequence[int]): ``(restaurant_x, restaurant_y)``.
            cus_pos (sequence[int]): ``(customer_x, customer_y)``.
            grid (GridMap | None): Map used for grid-centre conversion.

        Raises:
            ValueError: If coordinates are invalid.
        """
        values = validate_coordinates(list(res_pos) + list(cus_pos))
        grid = grid or GridMap()
        self.id = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = values[0], values[1]
        self.customer_x, self.customer_y = values[2], values[3]
        self.res_pos = grid.cell_center(self.restaurant_x, self.restaurant_y)
        self.cus_pos = grid.cell_center(self.customer_x, self.customer_y)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = 0
        self.distance = 0
        self.time_taken = None
        self.completion_time = None
        self.efficiency = 0.0

    @property
    def raw_coordinates(self):
        """Return the order in the input format ``[rx, ry, cx, cy]``."""
        return [self.restaurant_x, self.restaurant_y,
                self.customer_x, self.customer_y]

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_completed(self, completion_time):
        """Record delivery completion and derived efficiency metrics.

        Args:
            completion_time (int): Simulated time of delivery.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(self.completion_time - self.start_time, 0)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = 0.0
        self.status = STATUS_COMPLETED
        logger.info("Order %s completed at t=%s", self.id, self.completion_time)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "efficiency": self.efficiency,
        }
