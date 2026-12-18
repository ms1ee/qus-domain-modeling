"""Order data model and coordinate validation.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with integer coordinates in the range 0-800. Coordinates are snapped to the
nearest street intersection (multiples of 100).
"""

import itertools
import logging

import globalvar
from path_planner import GRID_SIZE, manhattan, snap_to_grid_line

logger = logging.getLogger(__name__)

ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering", "completed")


def parse_coordinates(values):
    """Validate a sequence of four integer coordinates.

    Args:
        values: Sequence of four values in the range 0-800.

    Returns:
        List of four ints.

    Raises:
        ValueError: If the length, type or range is invalid.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError("an order needs exactly 4 coordinates")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("coordinates must be integers")
        if not 0 <= value <= GRID_SIZE:
            raise ValueError(f"coordinate {value} is outside 0-{GRID_SIZE}")
        result.append(value)
    return result


def _to_point(pos):
    """Convert a (x, y) pair into validated integer coordinates."""
    pos = list(pos)
    if len(pos) != 2:
        raise ValueError("a location needs exactly 2 coordinates")
    x, y = parse_coordinates(pos + [0, 0])[:2]
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Globally unique order identifier.
        restaurant_x, restaurant_y (int): Snapped restaurant location.
        customer_x, customer_y (int): Snapped customer location.
        status (str): One of pending, assigned, picking_up, delivering,
            completed.
        rider_id (int or None): ID of the assigned rider.
        start_time (int): Tick at which the order was created.
        completion_time (int or None): Tick at which delivery finished.
        distance (float): Street distance from restaurant to customer.
        time_taken (int or None): Completion tick minus start tick.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order and transform its coordinates to the grid.

        Args:
            res_pos: (x, y) of the restaurant, integers 0-800.
            cus_pos: (x, y) of the customer, integers 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        rx, ry = _to_point(res_pos)
        cx, cy = _to_point(cus_pos)
        self.id = next(Order._id_sequence)
        self.restaurant_x = snap_to_grid_line(rx)
        self.restaurant_y = snap_to_grid_line(ry)
        self.customer_x = snap_to_grid_line(cx)
        self.customer_y = snap_to_grid_line(cy)
        self.status = "pending"
        self.rider_id = None
        self.start_time = globalvar.get_value("current_tick", 0)
        self.completion_time = None
        self.distance = float(
            manhattan(self.restaurant_pos, self.customer_pos)
        )
        self.time_taken = None
        logger.debug("Created order %s", self.id)

    @property
    def restaurant_pos(self):
        """Return the restaurant location as a tuple (x, y)."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the customer location as a tuple (x, y)."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick):
        """Mark the order as delivered at ``tick`` and record timing data.

        Args:
            tick: Simulation tick of delivery.
        """
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = "completed"
        logger.info("Order %s completed in %s ticks", self.id, self.time_taken)

    def to_list(self):
        """Return the order as ``[rx, ry, cx, cy]``."""
        return [self.restaurant_x, self.restaurant_y,
                self.customer_x, self.customer_y]

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "coordinates": self.to_list(),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r})"
