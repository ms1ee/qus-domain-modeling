"""Order data model: validated coordinates, lifecycle and statistics."""

import itertools

import globalvar
from path_planner import manhattan, snap_to_road, validate_point

_ORDER_IDS = itertools.count(1)


def _as_pair(point, label):
    """Convert a ``[x, y]`` sequence into validated integer coordinates."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a pair [x, y], got {point!r}")
    return validate_point(x, y, label)


def _now():
    """Return the current simulated tick."""
    value = globalvar.get_value("time", 0)
    return value if isinstance(value, int) else 0


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant position snapped to a street intersection.
        cus_pos: Customer position snapped to a street intersection.
        status: One of ``created``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        complete_time: Tick at which the order was delivered.
        distance: Street distance between restaurant and customer.
    """

    STATUSES = ("created", "assigned", "picking_up", "delivering", "completed")

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant coordinates in 0-800.
            cus_pos: ``[x, y]`` customer coordinates in 0-800.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        res_raw = _as_pair(res_pos, "restaurant")
        cus_raw = _as_pair(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.res_pos = snap_to_road(*res_raw)
        self.cus_pos = snap_to_road(*cus_raw)
        self.rider_id = None
        self.status = "created"
        self.start_time = _now()
        self.pickup_time = None
        self.complete_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def update_status(self, status, time=None):
        """Change the lifecycle status and record associated timestamps.

        Args:
            status: New status; must be one of :attr:`STATUSES`.
            time: Tick of the change (defaults to the current tick).

        Raises:
            ValueError: If *status* is unknown.
        """
        if status not in self.STATUSES:
            raise ValueError(f"unknown order status {status!r}")
        when = _now() if time is None else time
        self.status = status
        if status == "delivering" and self.pickup_time is None:
            self.pickup_time = when
        elif status == "completed":
            self.complete_time = when

    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def efficiency(self):
        """Return delivery efficiency as distance units per tick, or None."""
        taken = self.time_taken()
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "status": self.status,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r})"
