"""Order data model.

An order carries a restaurant point and a customer point, both snapped to the
top-left corner of their grid cell, plus its lifecycle and timing data.
"""

import logging

import globalvar
from path_planner import manhattan, snap_to_grid_point

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _next_order_id():
    """Return the next unique order ID and store the counter globally."""
    value = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", value)
    return value


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider or None.
        start_time: Simulated tick at which the order was created.
        completed_time: Tick of delivery or None.
        time_taken: Ticks from creation to delivery or None.
        distance: Street (Manhattan) distance from restaurant to customer.
    """

    def __init__(self, res_pos, cus_pos, order_id=None, start_time=None):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location (0-800).
            cus_pos: ``(x, y)`` customer location (0-800).
            order_id: Optional explicit ID (used when restoring state).
            start_time: Optional creation tick (defaults to the current time).
        """
        self.id = int(order_id) if order_id is not None else _next_order_id()
        self.res_pos = snap_to_grid_point(res_pos[0], res_pos[1])
        self.cus_pos = snap_to_grid_point(cus_pos[0], cus_pos[1])
        self.status = STATUS_PENDING
        self.rider_id = None
        if start_time is None:
            start_time = globalvar.get_value("time", 0)
        self.start_time = int(start_time)
        self.completed_time = None
        self.time_taken = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Record the assignment of this order to ``rider_id``.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def complete(self, now):
        """Mark the order as delivered at tick ``now``.

        Args:
            now: Current simulated tick.
        """
        self.completed_time = int(now)
        self.time_taken = max(0, self.completed_time - self.start_time)
        self.status = STATUS_COMPLETED
        logger.info("Order %d completed at tick %d", self.id, self.completed_time)

    @property
    def efficiency(self):
        """Delivery efficiency in street units per tick, or None if not completed."""
        if self.completed_time is None:
            return None
        return round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self):
        """Serialise the order to a JSON-compatible dict."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from a dict produced by :meth:`to_dict`."""
        order = cls(
            data["res_pos"],
            data["cus_pos"],
            order_id=int(data["id"]),
            start_time=int(data["start_time"]),
        )
        order.status = data.get("status", STATUS_PENDING)
        order.rider_id = data.get("rider_id")
        order.completed_time = data.get("completed_time")
        order.time_taken = data.get("time_taken")
        return order

    def __repr__(self):
        return "Order(id=%d, status=%s)" % (self.id, self.status)
