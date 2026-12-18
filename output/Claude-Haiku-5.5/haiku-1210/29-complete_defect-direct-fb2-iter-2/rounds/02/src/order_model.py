"""Order data model and coordinate validation.

An order is entered as ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with integer coordinates in the range 0-800. Each coordinate pair is converted
to the center of its 100x100 grid cell for pathfinding.
"""

import itertools
import logging

from config import MAP_SIZE
from path_planner import cell_of, manhattan, point_center

logger = logging.getLogger(__name__)

ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering", "completed")


def parse_coordinate(value):
    """Validate and convert a single coordinate.

    Args:
        value: An int, an integral float, or a string containing an integer.

    Returns:
        The coordinate as an int in the range 0..MAP_SIZE.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0..MAP_SIZE.
    """
    raw = value
    if isinstance(value, bool):
        raise TypeError("coordinates must be integers")
    if isinstance(value, float):
        if not value.is_integer():
            raise TypeError(f"'{raw}' is not an integer")
        value = int(value)
    elif isinstance(value, str):
        try:
            value = int(value.strip())
        except ValueError:
            raise TypeError(f"'{raw}' is not an integer") from None
    elif not isinstance(value, int):
        raise TypeError(f"'{raw}' is not an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def parse_point(point):
    """Validate an ``(x, y)`` pair and return it as a tuple of ints."""
    try:
        x_raw, y_raw = point
    except (TypeError, ValueError):
        raise ValueError("a point must contain exactly two coordinates") from None
    return parse_coordinate(x_raw), parse_coordinate(y_raw)


class Order:
    """A food delivery order from a restaurant to a customer."""

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order.

        Args:
            res_pos: ``(x, y)`` restaurant location, integers 0-800.
            cus_pos: ``(x, y)`` customer location, integers 0-800.

        Raises:
            ValueError: If a coordinate is out of range or malformed.
            TypeError: If a coordinate is not an integer.
        """
        self.id = next(Order._id_sequence)
        self.res_pos = parse_point(res_pos)
        self.cus_pos = parse_point(cus_pos)
        self.res_center = point_center(*self.res_pos)
        self.cus_center = point_center(*self.cus_pos)
        self.restaurant_cell = cell_of(*self.res_pos)
        self.customer_cell = cell_of(*self.cus_pos)
        self.distance = manhattan(self.res_center, self.cus_center)
        self.status = "pending"
        self.rider_id = None
        self.created_tick = 0
        self.start_tick = None
        self.completed_tick = None
        self.time_taken = None
        self.efficiency = None
        self.settled = False

    @classmethod
    def from_list(cls, values):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        if len(values) != 4:
            raise ValueError("an order requires exactly four coordinates")
        return cls(values[0:2], values[2:4])

    def assign_to(self, rider_id):
        """Record the rider this order has been assigned to."""
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def set_status(self, status):
        """Update the lifecycle status.

        Raises:
            ValueError: If the status is unknown.
        """
        if status not in ORDER_STATUSES:
            raise ValueError(f"unknown order status: {status}")
        self.status = status

    def mark_started(self, tick):
        """Record the tick at which a rider accepted the order (first time only)."""
        if self.start_tick is None:
            self.start_tick = tick

    def complete(self, tick):
        """Mark the order as delivered and compute delivery efficiency.

        Efficiency is the restaurant-to-customer distance divided by the number
        of ticks taken, in map units per tick.
        """
        self.status = "completed"
        self.completed_tick = tick
        start = self.start_tick if self.start_tick is not None else self.created_tick
        self.time_taken = max(0, tick - start)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        logger.info("Order %d completed at tick %d", self.id, tick)

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "distance": self.distance,
            "created_tick": self.created_tick,
            "start_tick": self.start_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
