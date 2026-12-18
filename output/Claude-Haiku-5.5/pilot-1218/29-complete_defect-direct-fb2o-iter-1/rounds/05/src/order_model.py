"""Order data model."""

import itertools

import globalvar
from grid import manhattan, snap_point

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res, raw_cus: Coordinates exactly as entered by the user.
        res_pos, cus_pos: Grid cell centres used for routing.
        status: "pending", "assigned", "picked_up" or "completed".
        rider_id: Assigned rider identifier or None.
        created_tick, assigned_tick, picked_up_tick, completed_tick: Timing.
        picked_up: True once the rider reached the restaurant.
        settled: True once completion has been processed by the system.
        late: True if delivery exceeded the late threshold.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos: ``(x, y)`` restaurant coordinate (0-800).
            cus_pos: ``(x, y)`` customer coordinate (0-800).
        """
        self.id = next(_ORDER_IDS)
        self.raw_res = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = snap_point(*self.raw_res)
        self.cus_pos = snap_point(*self.raw_cus)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.created_tick = _current_tick()
        self.assigned_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        self.picked_up = False
        self.settled = False
        self.late = False

    @property
    def distance(self):
        """Manhattan distance in map units between restaurant and customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self):
        """Ticks from order creation to delivery, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self):
        """Delivery efficiency in distance units per tick (0.0 if unknown)."""
        taken = self.time_taken
        if not taken:
            return 0.0
        return self.distance / taken

    def assign_to(self, rider_id):
        """Record that the order was assigned to ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _current_tick()

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant."""
        self.picked_up = True
        self.picked_up_tick = tick
        self.status = STATUS_PICKED_UP

    def mark_completed(self, tick):
        """Record delivery to the customer."""
        self.completed_tick = tick
        self.status = STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable summary of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 4),
            "late": self.late,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
