"""Order data model and lifecycle transitions."""

import itertools
import logging

import globalvar
from path_planner import PathPlanner, manhattan

logger = logging.getLogger("dispatch.order")

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_ACCEPTED = "accepted"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"


class Order:
    """A food delivery order from a restaurant to a customer.

    Input coordinates (range 0-800) are snapped to the nearest street
    intersection, which is the grid node used for pickup and delivery.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant (x, y) grid position.
        cus_pos: Customer (x, y) grid position.
        status: One of pending, assigned, accepted, picked_up, completed.
        rider_id: ID of the assigned rider or None.
        start_time: Tick at which the order was created.
        accept_time: Tick at which the rider accepted the order.
        pickup_time: Tick at which the food was picked up.
        completion_time: Tick at which the order was delivered.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant coordinates in 0-800.
            cus_pos: (x, y) customer coordinates in 0-800.

        Raises:
            ValueError: If a coordinate is outside the valid range.
        """
        self.id = next(Order._id_counter)
        self.res_pos = self._normalize(res_pos)
        self.cus_pos = self._normalize(cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("time", 0)
        self.accept_time = None
        self.pickup_time = None
        self.completion_time = None
        logger.info("Order %d created: %s -> %s",
                    self.id, self.res_pos, self.cus_pos)

    @staticmethod
    def _normalize(pos):
        """Validate and snap an (x, y) pair to grid nodes."""
        x, y = pos
        return (PathPlanner.snap_coordinate(x),
                PathPlanner.snap_coordinate(y))

    @classmethod
    def from_list(cls, values):
        """Create an order from ``[rx, ry, cx, cy]``.

        Args:
            values: Sequence of four integers.

        Returns:
            A new Order instance.
        """
        if len(values) != 4:
            raise ValueError("order requires exactly 4 coordinates")
        return cls((values[0], values[1]), (values[2], values[3]))

    @property
    def distance(self):
        """Return the street distance between restaurant and customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self):
        """Return ticks from creation to completion, or None if open."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self):
        """Return delivery distance per tick, or None if not completed."""
        taken = self.time_taken
        if taken is None:
            return None
        return round(self.distance / max(taken, 1), 2)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the given rider.

        Args:
            rider_id: ID of the selected rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_accepted(self, tick):
        """Record that the rider accepted the order at ``tick``."""
        self.status = STATUS_ACCEPTED
        self.accept_time = tick

    def mark_picked_up(self, tick):
        """Record that the food was collected at ``tick``."""
        self.status = STATUS_PICKED_UP
        self.pickup_time = tick

    def mark_completed(self, tick):
        """Record delivery completion at ``tick``."""
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        logger.info("Order %d completed at tick %d", self.id, tick)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "accept_time": self.accept_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status}, "
                f"res={self.res_pos}, cus={self.cus_pos})")
