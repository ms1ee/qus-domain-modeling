"""Order data model."""

import math

import globalvar
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _next_order_id():
    """Issue the next unique order id from the global counter."""
    value = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", value)
    return value


def _validate_point(point, label):
    """Validate an ``(x, y)`` pair of integers in the range 0-800.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} must contain exactly 2 coordinates")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= 800:
            raise ValueError(f"{label} coordinate {value} is outside 0-800")


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid-cell center ``(x, y)``.
        cus_pos: Customer grid-cell center ``(x, y)``.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Assigned rider id, or None.
        start_time: Tick when the order was created.
        assigned_time: Tick when the order was assigned to a rider.
        complete_time: Tick when the order was completed.
        time_taken: Ticks from creation to completion.
        distance: Euclidean distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos, order_id=None, start_time=None):
        """Create an order and convert its coordinates to cell centers.

        Args:
            res_pos: Restaurant ``(x, y)`` with values in 0-800.
            cus_pos: Customer ``(x, y)`` with values in 0-800.
            order_id: Optional explicit id (used when restoring state).
            start_time: Optional explicit creation tick.

        Raises:
            ValueError: If coordinates are not integers or are out of range.
        """
        _validate_point(res_pos, "restaurant")
        _validate_point(cus_pos, "customer")
        self.id = int(order_id) if order_id is not None else _next_order_id()
        self.res_pos = PathPlanner.cell_center(*res_pos)
        self.cus_pos = PathPlanner.cell_center(*cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        if start_time is None:
            start_time = globalvar.get_value("time", 0)
        self.start_time = int(start_time)
        self.assigned_time = None
        self.complete_time = None
        self.time_taken = None
        self.distance = math.hypot(self.cus_pos[0] - self.res_pos[0],
                                   self.cus_pos[1] - self.res_pos[1])

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to
        ``rider.orders``.
        """
        self.rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED
        self.assigned_time = globalvar.get_value("time", 0)

    def complete(self, time=None):
        """Mark the order as completed and record delivery statistics.

        Args:
            time: Completion tick. Defaults to the current global tick.
        """
        if time is None:
            time = globalvar.get_value("time", 0)
        self.status = STATUS_COMPLETED
        self.complete_time = int(time)
        self.time_taken = self.complete_time - self.start_time

    def efficiency(self):
        """Return delivery efficiency as distance units per tick.

        Returns:
            Float efficiency, or None if the order is not completed.
        """
        if self.time_taken is None:
            return None
        if self.time_taken <= 0:
            return self.distance
        return self.distance / self.time_taken

    def to_dict(self):
        """Serialize the order into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }

    @classmethod
    def from_dict(cls, data):
        """Restore an order from a dictionary produced by ``to_dict``."""
        order = cls(data["res_pos"], data["cus_pos"],
                    order_id=data["id"], start_time=data["start_time"])
        order.status = data.get("status", STATUS_PENDING)
        order.rider_id = data.get("rider_id")
        order.assigned_time = data.get("assigned_time")
        order.complete_time = data.get("complete_time")
        order.time_taken = data.get("time_taken")
        return order

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status!r}, "
                f"res={self.res_pos}, cus={self.cus_pos})")
