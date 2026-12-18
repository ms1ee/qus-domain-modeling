"""Order data model for the food delivery dispatch simulator.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with coordinates in 0-800. Coordinates are snapped to the nearest street
intersection (integer hundreds) so that riders can reach them on the road grid.
"""

import itertools
import logging

import globalvar
from path_planner import PathPlanner, snap_coordinate

logger = logging.getLogger(__name__)

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_counter = itertools.count(1)


def normalize_point(point):
    """Convert a raw ``[x, y]`` pair into snapped grid coordinates.

    Args:
        point: Two-element sequence of integer-convertible coordinates.

    Returns:
        Tuple ``(x, y)`` of multiples of 100 within 0-800.

    Raises:
        ValueError: If the sequence does not contain exactly two values.
    """
    if len(point) != 2:
        raise ValueError(f"a point needs exactly 2 coordinates, got {len(point)}")
    return (snap_coordinate(point[0]), snap_coordinate(point[1]))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of the ``STATUS_*`` constants (``"completed"`` after delivery).
        rider_id: Id of the assigned rider, or None.
        start_time: Simulated tick at which the order was created.
        complete_time: Simulated tick of delivery, or None.
        distance_travelled: Unit steps walked by the rider for this order.
        efficiency: Manhattan distance divided by time taken (units/tick).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to the street grid.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` (0-800).
            cus_pos: Customer coordinates ``[x, y]`` (0-800).
        """
        self.id = next(_order_counter)
        self.res_pos = normalize_point(res_pos)
        self.cus_pos = normalize_point(cus_pos)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = globalvar.get_value("time", 0)
        self.complete_time = None
        self.distance_travelled = 0
        self.efficiency = None
        logger.debug("Order %s created: %s -> %s", self.id, self.res_pos, self.cus_pos)

    @property
    def distance(self):
        """Manhattan distance between restaurant and customer."""
        return PathPlanner.manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self):
        """Ticks between creation and completion, or None if unfinished."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def assign_to(self, rider_id):
        """Record the rider assigned to this order.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the chosen rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, time):
        """Mark the order as delivered and record completion statistics.

        Args:
            time: Simulated tick at which the customer received the food.
        """
        if self.status == STATUS_COMPLETED:
            return
        self.status = STATUS_COMPLETED
        self.complete_time = int(time)
        taken = max(1, self.complete_time - self.start_time)
        self.efficiency = round(self.distance / taken, 2)
        logger.info("Order %s completed at tick %s", self.id, self.complete_time)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "distance_travelled": self.distance_travelled,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
