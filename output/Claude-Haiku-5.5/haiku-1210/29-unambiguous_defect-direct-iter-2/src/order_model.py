"""Order data model: coordinates, lifecycle status and efficiency metrics."""

import itertools
import math

from globalvar import get_value
from grid import manhattan, snap_to_cell_center, validate_coordinate

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

_id_counter = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique, auto-incremented order identifier.
        raw_res_pos, raw_cus_pos: Coordinates exactly as entered by the user.
        res_pos, cus_pos: Grid cell centres used for routing.
        status: One of the ``ORDER_*`` constants.
        rider_id: Identifier of the assigned rider, or None.
        rider_speed: Speed of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time, picked_up_time, complete_time: Lifecycle ticks.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates in 0..800.
            cus_pos: ``(x, y)`` customer coordinates in 0..800.

        Raises:
            ValueError: If a coordinate is malformed or out of range.
        """
        raw_res = self._validate_point(res_pos, "restaurant")
        raw_cus = self._validate_point(cus_pos, "customer")
        self.id = next(_id_counter)
        self.raw_res_pos = raw_res
        self.raw_cus_pos = raw_cus
        self.res_pos = snap_to_cell_center(*raw_res)
        self.cus_pos = snap_to_cell_center(*raw_cus)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.rider_speed = None
        self.start_time = get_value("time", 0)
        self.assigned_time = None
        self.picked_up_time = None
        self.complete_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    @staticmethod
    def _validate_point(point, name):
        """Validate a two-element coordinate sequence."""
        if len(point) != 2:
            raise ValueError(f"{name} location needs exactly 2 coordinates")
        return (
            validate_coordinate(int(point[0]), f"{name} x"),
            validate_coordinate(int(point[1]), f"{name} y"),
        )

    @classmethod
    def from_list(cls, values):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        if len(values) != 4:
            raise ValueError("order needs exactly 4 coordinates")
        return cls((values[0], values[1]), (values[2], values[3]))

    @property
    def is_completed(self):
        """True once the order has been delivered."""
        return self.status == ORDER_COMPLETED

    def assign_to(self, rider_id, speed=None):
        """Record the assigned rider.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the chosen rider.
            speed: Speed of the chosen rider (used for efficiency metrics).
        """
        self.rider_id = rider_id
        self.rider_speed = speed
        self.status = ORDER_ASSIGNED
        self.assigned_time = get_value("time", 0)

    def mark_picked_up(self, time=None):
        """Mark the order as picked up at the restaurant."""
        self.status = ORDER_DELIVERING
        self.picked_up_time = get_value("time", 0) if time is None else time

    def complete(self, time=None):
        """Mark the order as completed and record the completion time."""
        self.status = ORDER_COMPLETED
        self.complete_time = get_value("time", 0) if time is None else time

    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def ideal_ticks(self):
        """Return the ideal delivery time at the rider's speed, or None."""
        if not self.rider_speed:
            return None
        return math.ceil(self.distance / self.rider_speed)

    def efficiency(self):
        """Return ``ideal_ticks / actual_ticks`` (1.0 is perfect), or None."""
        taken = self.time_taken()
        ideal = self.ideal_ticks()
        if taken is None or ideal is None:
            return None
        if taken <= 0:
            return 1.0
        return round(ideal / taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "efficiency": self.efficiency(),
        }
